import json
import logging
from pathlib import Path
from urllib.parse import urlparse

import discord
from discord import app_commands
import dice
import profiles
import problem_logging
import rulesets
import table_render


CONFIG_PATH = Path(__file__).with_name("config.json")


def load_config():
    try:
        with CONFIG_PATH.open(encoding="utf-8") as file:
            config = json.load(file)
        token = config["bot_token"]
        proxy = config["proxy"]
        enabled = proxy["enabled"]
        url = proxy["url"]
        if not isinstance(token, str) or not token.strip():
            raise ValueError("Укажите bot_token в config.json")
        if not isinstance(enabled, bool) or not isinstance(url, str):
            raise ValueError("Проверьте настройки proxy в config.json")
        if enabled:
            parsed = urlparse(url)
            if parsed.scheme != "http" or not parsed.hostname or not parsed.port:
                raise ValueError("Укажите адрес HTTP-прокси с портом в config.json")
        return token.strip(), url if enabled else None
    except (OSError, json.JSONDecodeError, KeyError, TypeError, ValueError) as error:
        raise SystemExit(f"Ошибка конфигурации: {error}") from None


class GreetingBot(discord.Client):
    def __init__(self, proxy):
        super().__init__(intents=discord.Intents.default(), proxy=proxy)
        self.tree = app_commands.CommandTree(self)

    async def setup_hook(self):
        await self.tree.sync()

    async def on_ready(self):
        logging.info("Бот подключён: %s", self.user)


def main():
    token, proxy = load_config()
    bot = GreetingBot(proxy)

    @bot.tree.command(name="hello", description="Поздороваться с ботом")
    async def hello(interaction: discord.Interaction):
        await interaction.response.send_message("Привет! Я на связи 👋")

    @bot.tree.command(name="roll", description="Бросить кости: 2d6+3, 1к20-2 или 3v")
    @app_commands.describe(expression="Количество и тип костей, например 2d6+3 или 3v")
    async def roll(interaction: discord.Interaction, expression: str):
        try:
            results, total, is_vitruviy, modifier = dice.roll_expression(expression)
        except ValueError as error:
            await interaction.response.send_message(str(error), ephemeral=True)
            return
        player = discord.utils.escape_markdown(interaction.user.display_name)
        notation = expression.strip().lower()
        result = f"Успехов: **{total}**" if is_vitruviy else f"Модификатор: {modifier:+d}\nИтого: **{total}**"
        await interaction.response.send_message(
            f"🎲 **{player}** бросает `{notation}`\nВыпало: **{', '.join(map(str, results))}**\n{result}",
            allowed_mentions=discord.AllowedMentions.none(),
        )

    profile_group = app_commands.Group(name="profile", description="Профили игроков", guild_only=True)

    async def owner_only(interaction):
        if interaction.guild is None or interaction.user.id != interaction.guild.owner_id:
            await interaction.response.send_message("Редактировать профили может только владелец сервера.", ephemeral=True)
            return False
        return True

    @profile_group.command(name="create", description="Создать профиль игрока (владелец сервера)")
    async def create_profile(interaction: discord.Interaction, player: discord.Member,
                             name: str, today: str, body: int, movement: int,
                             attention: int, thinking: int, influence: int, will: int):
        if not await owner_only(interaction):
            return
        if not name.strip() or not today.strip() or len(name) > 100 or len(today) > 500:
            await interaction.response.send_message("Имя и игровое время обязательны (до 100 и 500 символов).", ephemeral=True)
            return
        profiles.create_profile(interaction.guild_id, player.id, "vitruviy", profiles.create(name.strip(), [body, movement, attention, thinking, influence, will], today.strip()))
        await interaction.response.send_message(f"Профиль для {player.mention} создан.", ephemeral=True)

    @profile_group.command(name="set", description="Изменить имя, стат или запись (владелец сервера)")
    @app_commands.choices(section=[app_commands.Choice(name=s, value=s) for s in ("Имя", "Статы", *profiles.SECTIONS)])
    async def set_entry(interaction: discord.Interaction, player: discord.Member,
                        section: app_commands.Choice[str], parameter: str, value: str,
                        rule: str = None, profile_ref: str = None):
        if not await owner_only(interaction):
            return
        try:
            profile = profiles.load(interaction.guild_id, player.id, profile_ref)
        except ValueError:
            await interaction.response.send_message("Неверный идентификатор профиля.", ephemeral=True)
            return
        if profile is None:
            await interaction.response.send_message("Профиль не найден.", ephemeral=True)
            return
        key, value = parameter.strip(), value.strip()
        if not key or not value or len(key) > 100 or len(value) > 500:
            await interaction.response.send_message("Параметр и значение обязательны (до 100 и 500 символов).", ephemeral=True)
            return
        part = section.value
        ruleset = rulesets.get(profiles.ruleset_id(profile))
        kinds = dict(ruleset.sections)
        if part != "Имя" and part not in kinds:
            await interaction.response.send_message("В этом рулсете нет такого раздела.", ephemeral=True)
            return
        kind = kinds.get(part)
        rule = getattr(ruleset, "normalize_roll_rule", str.strip)(rule) if rule else None
        if rule and (kind != "skills" or not ruleset.valid_roll_rule(rule)):
            await interaction.response.send_message("Недопустимое правило броска для этого рулсета или раздела.", ephemeral=True)
            return
        if part == "Имя":
            if len(value) > 100:
                await interaction.response.send_message("Имя должно быть не длиннее 100 символов.", ephemeral=True)
                return
            profile["имя"] = value
        else:
            if kind == "stats":
                matches = [s for s in profile[part] if s.casefold() == key.casefold()]
                if not matches:
                    await interaction.response.send_message("Неизвестный стат. Укажите одно из шести названий профиля.", ephemeral=True)
                    return
                key = matches[0]
            if kind == "journal" and key.casefold() == "сегодня":
                key = "сегодня"
            if kind == "total" and key.casefold() == "итог":
                await interaction.response.send_message("Итог вычисляется автоматически.", ephemeral=True)
                return
            if kind in ("stats", "total"):
                try:
                    value = int(value)
                    if abs(value) > 10**12:
                        raise ValueError
                except ValueError:
                    await interaction.response.send_message("Значение должно быть целым числом от -1000000000000 до 1000000000000.", ephemeral=True)
                    return
                if kind == "stats":
                    try:
                        getattr(ruleset, "validate_stat", lambda name, value: None)(key, value)
                    except ValueError as error:
                        await interaction.response.send_message(str(error), ephemeral=True)
                        return
            if kind == "skills":
                previous = profile[part].get(key)
                existing_rule = previous.get("правило") if isinstance(previous, dict) else None
                profile[part][key] = {"описание": value, "правило": rule or existing_rule}
            else:
                profile[part][key] = value
        profiles.save(interaction.guild_id, player.id, profile, profile_ref)
        await interaction.response.send_message("Профиль обновлён.", ephemeral=True)

    @profile_group.command(name="remove", description="Удалить необязательную запись (владелец сервера)")
    @app_commands.choices(section=[app_commands.Choice(name=s, value=s) for s in profiles.SECTIONS])
    async def remove_entry(interaction: discord.Interaction, player: discord.Member,
                           section: app_commands.Choice[str], parameter: str, profile_ref: str = None):
        if not await owner_only(interaction):
            return
        try:
            profile = profiles.load(interaction.guild_id, player.id, profile_ref)
        except ValueError:
            await interaction.response.send_message("Неверный идентификатор профиля.", ephemeral=True)
            return
        if profile is None:
            await interaction.response.send_message("Профиль не найден.", ephemeral=True)
            return
        key = parameter.strip()
        kind = dict(rulesets.get(profiles.ruleset_id(profile)).sections).get(section.value)
        if kind is None:
            await interaction.response.send_message("В этом рулсете нет такого раздела.", ephemeral=True)
            return
        if kind == "stats" or (kind == "journal" and key.casefold() == "сегодня") or (kind == "total" and key.casefold() == "итог"):
            await interaction.response.send_message("Эту обязательную запись удалить нельзя.", ephemeral=True)
            return
        if key not in profile[section.value]:
            await interaction.response.send_message("Запись не найдена.", ephemeral=True)
            return
        del profile[section.value][key]
        profiles.save(interaction.guild_id, player.id, profile, profile_ref)
        await interaction.response.send_message("Запись удалена.", ephemeral=True)

    async def show_profile_section(interaction, player_id, section, profile_id=None):
        profile = profiles.load(interaction.guild_id, player_id, profile_id)
        if profile is None:
            await interaction.response.send_message("Профиль не найден.", ephemeral=True)
            return
        title = f"Профиль: {profile['имя']}\n{section}"
        ruleset = rulesets.get(profiles.ruleset_id(profile))
        kind = dict(ruleset.sections).get(section)
        if kind is None:
            await interaction.response.send_message("Такого раздела в этом рулсете нет.", ephemeral=True)
            return
        display_section = getattr(ruleset, "display_section", lambda name, entries: entries)
        displayed_profile = dict(profile)
        displayed_profile[section] = display_section(section, profile[section])
        if kind == "skills" or section == "Контакты":
            lines = []
            for key, value in displayed_profile[section].items():
                if kind == "skills" and isinstance(value, dict):
                    lines.append(f"{key} — {value.get('описание', '')} | {value.get('правило') or 'правило не задано'}")
                else:
                    lines.append(f"{key} — {value}")
            pages = []
            current = ""
            for line in lines or ["Нет записей"]:
                if current and len(current) + len(line) + 1 > 1800:
                    pages.append(current)
                    current = ""
                current = f"{current}\n{line}" if current else line
            if current:
                pages.append(current)
            messages = pages
        else:
            pages = table_render.format_section(displayed_profile, section, sum(profile[section].values()) if kind == "total" else 0, is_total=kind == "total")
            messages = [f"```\n{page}\n```" for page in pages]
        await interaction.response.send_message(f"{title}\n{messages[0]}", ephemeral=True, allowed_mentions=discord.AllowedMentions.none())
        for message in messages[1:]:
            await interaction.followup.send(message, ephemeral=True, allowed_mentions=discord.AllowedMentions.none())

    class ProfileView(discord.ui.View):
        def __init__(self, player_id, sections, profile_id=None):
            super().__init__(timeout=600)
            self.player_id = player_id
            self.profile_id = profile_id
            select = discord.ui.Select(
                placeholder="Выберите раздел профиля",
                options=[discord.SelectOption(label=section, value=section) for section in sections],
            )
            select.callback = self.show_section
            self.add_item(select)

        async def show_section(self, interaction):
            await show_profile_section(interaction, self.player_id, self.children[0].values[0], self.profile_id)

    @profile_group.command(name="view", description="Посмотреть свой профиль или профиль другого игрока")
    async def view_profile(interaction: discord.Interaction, player: discord.Member = None):
        player = player or interaction.user
        profile = profiles.load(interaction.guild_id, player.id)
        if profile is None:
            await interaction.response.send_message("Профиль не найден.", ephemeral=True)
            return
        await interaction.response.send_message(
            f"Профиль: {profile['имя']}\nВыберите раздел:",
            view=ProfileView(player.id, [name for name, _ in rulesets.get(profiles.ruleset_id(profile)).sections]), ephemeral=True, allowed_mentions=discord.AllowedMentions.none(),
        )

    bot.tree.add_command(profile_group)

    class ProfileForm(discord.ui.Modal):
        def __init__(self, action, player, section=None, ruleset_id="vitruviy", kind=None, profile_id=None):
            super().__init__(title={"create": "Создать профиль", "set": "Изменить запись", "remove": "Удалить запись"}[action])
            self.action, self.player, self.section = action, player, section
            self.ruleset_id = ruleset_id
            self.kind = kind
            self.profile_id = profile_id
            if action == "create":
                self.name_input = discord.ui.TextInput(label="Имя персонажа", max_length=100)
                self.add_item(self.name_input)
                if ruleset_id == "vitruviy":
                    self.today_input = discord.ui.TextInput(label="Сегодня (игровое время)", max_length=500)
                    self.stats_input = discord.ui.TextInput(label="6 статов через запятую", placeholder="Телосложение, Движение, Внимание, Мышление, Влияние, Воля")
                    self.add_item(self.today_input)
                    self.add_item(self.stats_input)
            else:
                self.parameter_input = discord.ui.TextInput(label="Параметр", max_length=100, default="имя" if section == "Имя" else None)
                self.add_item(self.parameter_input)
                if action == "set":
                    self.value_input = discord.ui.TextInput(label="Значение", max_length=500, style=discord.TextStyle.paragraph)
                    self.add_item(self.value_input)
                    if kind == "skills":
                        self.rule_input = discord.ui.TextInput(label="Правило броска (необязательно)", max_length=40, required=False)
                        self.add_item(self.rule_input)

        async def on_submit(self, interaction):
            if not await owner_only(interaction):
                return
            if self.action == "create":
                if self.ruleset_id != "vitruviy":
                    name = self.name_input.value.strip()
                    if not name:
                        await interaction.response.send_message("Имя обязательно.", ephemeral=True)
                        return
                    ruleset = rulesets.get(self.ruleset_id)
                    profiles.create_profile(interaction.guild_id, self.player.id, self.ruleset_id, ruleset.create(name))
                    await interaction.response.send_message("Профиль создан.", ephemeral=True)
                    return
                try:
                    stats = [int(value.strip()) for value in self.stats_input.value.split(",")]
                    if len(stats) != 6 or any(abs(value) > 10**12 for value in stats):
                        raise ValueError
                except ValueError:
                    await interaction.response.send_message("Укажите шесть целых чисел через запятую (каждое от -1000000000000 до 1000000000000).", ephemeral=True)
                    return
                await create_profile.callback(interaction, self.player, self.name_input.value, self.today_input.value, *stats)
            elif self.action == "set":
                rule = self.rule_input.value if self.kind == "skills" else None
                await set_entry.callback(interaction, self.player, app_commands.Choice(name=self.section, value=self.section), self.parameter_input.value, self.value_input.value, rule, self.profile_id)
            else:
                await remove_entry.callback(interaction, self.player, app_commands.Choice(name=self.section, value=self.section), self.parameter_input.value, self.profile_id)

    class SectionView(discord.ui.View):
        def __init__(self, action, player, guild_id, profile_id):
            super().__init__(timeout=600)
            profile = profiles.load(guild_id, player.id, profile_id)
            available_sections = tuple(name for name, _ in rulesets.get(profiles.ruleset_id(profile)).sections)
            sections = ("Имя", *available_sections) if action == "set" else available_sections
            select = discord.ui.Select(placeholder="Выберите раздел", options=[discord.SelectOption(label=s, value=s) for s in sections])

            async def selected(interaction):
                if await owner_only(interaction):
                    section = select.values[0]
                    kind = dict(rulesets.get(profiles.ruleset_id(profile)).sections).get(section)
                    await interaction.response.send_modal(ProfileForm(action, player, section, kind=kind, profile_id=profile_id))

            select.callback = selected
            self.add_item(select)

    class RulesetPicker(discord.ui.View):
        def __init__(self, player):
            super().__init__(timeout=600)
            options = [discord.SelectOption(label=r.name, value=r.id) for r in rulesets.available().values()]
            select = discord.ui.Select(placeholder="Выберите рулсет", options=options)

            async def selected(interaction):
                if await owner_only(interaction):
                    await interaction.response.send_modal(ProfileForm("create", player, ruleset_id=select.values[0]))

            select.callback = selected
            self.add_item(select)

    class ProfilePicker(discord.ui.View):
        def __init__(self, guild_id, player, viewer_id, preview=False, edit_action=None):
            super().__init__(timeout=600)
            self.player, self.viewer_id, self.preview = player, viewer_id, preview
            self.edit_action = edit_action
            self.entries = profiles.list_profiles(guild_id, player.id)
            self.page = 0
            self.build()

        def build(self):
            self.clear_items()
            start = self.page * 25
            options = [discord.SelectOption(label=p.get("имя", "Без имени")[:100], description=f"{rulesets.get(profiles.ruleset_id(p)).name} · {pid[:8]}"[:100], value=pid) for pid, p in self.entries[start:start + 25]]
            select = discord.ui.Select(placeholder="Выберите профиль и рулсет", options=options, row=0)

            async def selected(interaction):
                if interaction.user.id != self.viewer_id:
                    await interaction.response.send_message("Это меню принадлежит другому игроку.", ephemeral=True)
                    return
                profile_id = select.values[0]
                if self.edit_action:
                    if not await owner_only(interaction):
                        return
                    profile = profiles.load(interaction.guild_id, self.player.id, profile_id)
                    if profile is None:
                        await interaction.response.send_message("Профиль больше не существует.", ephemeral=True)
                        return
                    await interaction.response.send_message("Выберите раздел профиля:", view=SectionView(self.edit_action, self.player, interaction.guild_id, profile_id), ephemeral=True)
                    return
                if not self.preview:
                    profiles.select_profile(interaction.guild_id, self.player.id, profile_id)
                profile = profiles.load(interaction.guild_id, self.player.id, profile_id)
                if profile is None:
                    await interaction.response.send_message("Профиль больше не существует.", ephemeral=True)
                    return
                owner = not self.preview and interaction.user.id == interaction.guild.owner_id
                await interaction.response.send_message(menu_title(profile, self.preview), view=MenuView(owner, self.player.id, profile_id, profile, self.preview), ephemeral=True, allowed_mentions=discord.AllowedMentions.none())

            select.callback = selected
            self.add_item(select)
            if len(self.entries) > 25:
                for label, direction, disabled in (("← Назад", -1, self.page == 0), ("Далее →", 1, start + 25 >= len(self.entries))):
                    button = discord.ui.Button(label=label, disabled=disabled, row=1)

                    async def turn(interaction, direction=direction):
                        if interaction.user.id != self.viewer_id:
                            await interaction.response.send_message("Это меню принадлежит другому игроку.", ephemeral=True)
                            return
                        self.page += direction
                        self.build()
                        await interaction.response.edit_message(view=self)

                    button.callback = turn
                    self.add_item(button)

    class PlayerView(discord.ui.View):
        def __init__(self, action):
            super().__init__(timeout=600)
            select = discord.ui.UserSelect(placeholder="Выберите игрока")

            async def selected(interaction):
                if action != "view" and not await owner_only(interaction):
                    return
                player = select.values[0]
                if action == "view":
                    if not await owner_only(interaction):
                        return
                    choices = profiles.list_profiles(interaction.guild_id, player.id)
                    if not choices:
                        await interaction.response.send_message("Профилей у игрока пока нет.", ephemeral=True)
                        return
                    await interaction.response.send_message("Выберите профиль игрока:", view=ProfilePicker(interaction.guild_id, player, interaction.user.id, preview=True), ephemeral=True)
                elif action == "create":
                    await interaction.response.send_message("Выберите рулсет:", view=RulesetPicker(player), ephemeral=True)
                else:
                    if not profiles.list_profiles(interaction.guild_id, player.id):
                        await interaction.response.send_message("Профиль не найден.", ephemeral=True)
                        return
                    await interaction.response.send_message("Выберите профиль игрока:", view=ProfilePicker(interaction.guild_id, player, interaction.user.id, edit_action=action), ephemeral=True)

            select.callback = selected
            self.add_item(select)

    class RollView(discord.ui.View):
        def __init__(self, player_id, profile_id, viewer_id, action, choices, preview=False):
            super().__init__(timeout=600)
            self.player_id, self.profile_id, self.viewer_id, self.action, self.choices, self.preview = player_id, profile_id, viewer_id, action, choices, preview
            self.page = 0
            self.build()

        def build(self):
            self.clear_items()
            start = self.page * 25
            names = self.choices[start:start + 25]
            select = discord.ui.Select(
                placeholder="Выберите действие",
                options=[discord.SelectOption(label=name[:100], value=str(start + index)) for index, name in enumerate(names)],
                row=0,
            )

            async def selected(interaction):
                if interaction.user.id != self.viewer_id:
                    await interaction.response.send_message("Это меню принадлежит другому игроку.", ephemeral=True)
                    return
                if self.preview:
                    await interaction.response.send_message("В режиме просмотра чужого профиля броски не выполняются.", ephemeral=True)
                    return
                profile = profiles.load(interaction.guild_id, self.player_id, self.profile_id)
                if profile is None:
                    await interaction.response.send_message("Профиль не найден.", ephemeral=True)
                    return
                name = self.choices[int(select.values[0])]
                try:
                    ruleset = rulesets.get(profiles.ruleset_id(profile))
                    result = ruleset.roll(profile, self.action, name)
                except (ValueError, KeyError, TypeError) as error:
                    await interaction.response.send_message(f"Не удалось выполнить бросок: {error}", ephemeral=True)
                    return
                player_name = discord.utils.escape_markdown(interaction.user.display_name)
                text = f"🎲 **{player_name}** — {result}"
                await interaction.response.send_message(text, allowed_mentions=discord.AllowedMentions.none())

            select.callback = selected
            self.add_item(select)
            if len(self.choices) > 25:
                for label, direction, disabled in (("← Назад", -1, self.page == 0), ("Далее →", 1, start + 25 >= len(self.choices))):
                    button = discord.ui.Button(label=label, disabled=disabled, row=1)

                    async def turn(interaction, direction=direction):
                        if interaction.user.id != self.viewer_id:
                            await interaction.response.send_message("Это меню принадлежит другому игроку.", ephemeral=True)
                            return
                        self.page += direction
                        self.build()
                        await interaction.response.edit_message(view=self)

                    button.callback = turn
                    self.add_item(button)

    async def open_roll(interaction, action, player_id, profile_id, preview=False):
        profile = profiles.load(interaction.guild_id, player_id, profile_id)
        if profile is None:
            await interaction.response.send_message("Сначала владелец сервера должен создать вам профиль.", ephemeral=True)
            return
        ruleset = rulesets.get(profiles.ruleset_id(profile))
        choices = ruleset.roll_choices(profile, action)
        if not choices:
            await interaction.response.send_message("В профиле пока нет навыков.", ephemeral=True)
            return
        await interaction.response.send_message("Выберите пункт:", view=RollView(player_id, profile_id, interaction.user.id, action, choices, preview), ephemeral=True)

    def menu_title(profile, preview=False):
        prefix = "Просмотр меню игрока\n" if preview else ""
        return f"{prefix}Профиль: {profile['имя']} · {rulesets.get(profiles.ruleset_id(profile)).name}\nВыберите раздел:"

    class EmptyMenu(discord.ui.View):
        def __init__(self, owner):
            super().__init__(timeout=600)
            if not owner:
                self.clear_items()

        @discord.ui.button(label="Создать профиль", style=discord.ButtonStyle.success)
        async def create_button(self, interaction, button):
            if await owner_only(interaction):
                await interaction.response.send_message("Выберите игрока:", view=PlayerView("create"), ephemeral=True)

        @discord.ui.button(label="Профиль игрока")
        async def other_profile(self, interaction, button):
            if await owner_only(interaction):
                await interaction.response.send_message("Выберите игрока:", view=PlayerView("view"), ephemeral=True)

        @discord.ui.button(label="Изменить запись")
        async def set_button(self, interaction, button):
            if await owner_only(interaction):
                await interaction.response.send_message("Выберите игрока:", view=PlayerView("set"), ephemeral=True)

        @discord.ui.button(label="Удалить запись", style=discord.ButtonStyle.danger)
        async def remove_button(self, interaction, button):
            if await owner_only(interaction):
                await interaction.response.send_message("Выберите игрока:", view=PlayerView("remove"), ephemeral=True)

    class MenuView(discord.ui.View):
        def __init__(self, owner, player_id, profile_id, profile, preview=False):
            super().__init__(timeout=600)
            if not owner:
                for item in list(self.children):
                    self.remove_item(item)
            ruleset = rulesets.get(profiles.ruleset_id(profile))
            sections = [name for name, _ in ruleset.sections]
            if len(sections) > 10:
                raise ValueError("Рулсет поддерживает не более 10 разделов в меню")
            for index, section in enumerate(sections):
                button = discord.ui.Button(label=section, style=discord.ButtonStyle.primary, row=index // 5)

                async def selected(interaction, section=section):
                    await show_profile_section(interaction, player_id, section, profile_id)

                button.callback = selected
                self.add_item(button)

            for label, action in ruleset.actions:
                button = discord.ui.Button(label=label, style=discord.ButtonStyle.success, row=3)

                async def roll_selected(interaction, action=action):
                    await open_roll(interaction, action, player_id, profile_id, preview)

                button.callback = roll_selected
                self.add_item(button)

            change = discord.ui.Button(label="Выбрать профиль", row=4)

            async def choose_profile(interaction):
                player = discord.Object(id=player_id)
                entries = profiles.list_profiles(interaction.guild_id, player_id)
                if not entries:
                    await interaction.response.send_message("Профилей пока нет.", ephemeral=True)
                    return
                await interaction.response.send_message("Выберите профиль:", view=ProfilePicker(interaction.guild_id, player, interaction.user.id, preview=preview), ephemeral=True)

            change.callback = choose_profile
            self.add_item(change)

        @discord.ui.button(label="Профиль игрока", row=2)
        async def other_profile(self, interaction, button):
            await interaction.response.send_message("Выберите игрока:", view=PlayerView("view"), ephemeral=True)

        @discord.ui.button(label="Создать профиль", style=discord.ButtonStyle.success, custom_id="menu_create", row=2)
        async def create_button(self, interaction, button):
            if await owner_only(interaction):
                await interaction.response.send_message("Выберите игрока:", view=PlayerView("create"), ephemeral=True)

        @discord.ui.button(label="Изменить запись", custom_id="menu_set", row=2)
        async def set_button(self, interaction, button):
            if await owner_only(interaction):
                await interaction.response.send_message("Выберите игрока:", view=PlayerView("set"), ephemeral=True)

        @discord.ui.button(label="Удалить запись", style=discord.ButtonStyle.danger, custom_id="menu_remove", row=2)
        async def remove_button(self, interaction, button):
            if await owner_only(interaction):
                await interaction.response.send_message("Выберите игрока:", view=PlayerView("remove"), ephemeral=True)

    @bot.tree.command(name="menu", description="Открыть меню игрового бота")
    @app_commands.guild_only()
    async def menu(interaction: discord.Interaction):
        profile_id = profiles.selected_id(interaction.guild_id, interaction.user.id)
        profile = profiles.load(interaction.guild_id, interaction.user.id, profile_id)
        if profile is None:
            await interaction.response.send_message("Ваш профиль ещё не создан. Обратитесь к владельцу сервера.", view=EmptyMenu(interaction.user.id == interaction.guild.owner_id), ephemeral=True)
            return
        await interaction.response.send_message(menu_title(profile), view=MenuView(interaction.user.id == interaction.guild.owner_id, interaction.user.id, profile_id, profile), ephemeral=True, allowed_mentions=discord.AllowedMentions.none())

    bot.run(token, log_handler=None)


if __name__ == "__main__":
    problem_logging.configure(Path(__file__).with_name("logs"))
    try:
        main()
    except SystemExit as error:
        if error.code not in (None, 0):
            logging.error("Не удалось запустить бота: %s", error.code)
        raise
    except Exception:
        logging.exception("Бот завершился с ошибкой")
        raise
