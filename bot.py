import json
import logging
from pathlib import Path
from urllib.parse import urlparse

import discord
from discord import app_commands
import dice
import profiles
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
    logging.basicConfig(level=logging.INFO)
    token, proxy = load_config()
    bot = GreetingBot(proxy)

    @bot.tree.command(name="hello", description="Поздороваться с ботом")
    async def hello(interaction: discord.Interaction):
        await interaction.response.send_message("Привет! Я на связи 👋")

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
        if profiles.load(interaction.guild_id, player.id) is not None:
            await interaction.response.send_message("У этого игрока уже есть профиль.", ephemeral=True)
            return
        profiles.save(interaction.guild_id, player.id, profiles.create(name.strip(), [body, movement, attention, thinking, influence, will], today.strip()))
        await interaction.response.send_message(f"Профиль для {player.mention} создан.", ephemeral=True)

    @profile_group.command(name="set", description="Изменить имя, стат или запись (владелец сервера)")
    @app_commands.choices(section=[app_commands.Choice(name=s, value=s) for s in ("Имя", "Статы", *profiles.SECTIONS)])
    async def set_entry(interaction: discord.Interaction, player: discord.Member,
                        section: app_commands.Choice[str], parameter: str, value: str,
                        rule: str = None):
        if not await owner_only(interaction):
            return
        profile = profiles.load(interaction.guild_id, player.id)
        if profile is None:
            await interaction.response.send_message("Профиль не найден.", ephemeral=True)
            return
        key, value = parameter.strip(), value.strip()
        if not key or not value or len(key) > 100 or len(value) > 500:
            await interaction.response.send_message("Параметр и значение обязательны (до 100 и 500 символов).", ephemeral=True)
            return
        part = section.value
        rule = rule.strip().upper() if rule else None
        if rule and (part != "Знания и навыки" or not profiles.valid_roll_rule(rule)):
            await interaction.response.send_message("Правило доступно для навыков: BODY, MOV, ATT, THI, INF или WILL, при необходимости с +числом (например THI+1).", ephemeral=True)
            return
        if part == "Имя":
            if len(value) > 100:
                await interaction.response.send_message("Имя должно быть не длиннее 100 символов.", ephemeral=True)
                return
            profile["имя"] = value
        else:
            if part == "Статы":
                matches = [s for s in profiles.STATS if s.casefold() == key.casefold()]
                if not matches:
                    await interaction.response.send_message("Неизвестный стат. Укажите одно из шести названий профиля.", ephemeral=True)
                    return
                key = matches[0]
            if part == "Записи" and key.casefold() == "сегодня":
                key = "сегодня"
            if part == "Доходы / расходы" and key.casefold() == "итог":
                await interaction.response.send_message("Итог вычисляется автоматически.", ephemeral=True)
                return
            if part in ("Статы", "Доходы / расходы"):
                try:
                    value = int(value)
                    if abs(value) > 10**12:
                        raise ValueError
                except ValueError:
                    await interaction.response.send_message("Значение должно быть целым числом от -1000000000000 до 1000000000000.", ephemeral=True)
                    return
            if part == "Знания и навыки":
                previous = profile[part].get(key)
                existing_rule = previous.get("правило") if isinstance(previous, dict) else None
                profile[part][key] = {"описание": value, "правило": rule or existing_rule}
            else:
                profile[part][key] = value
        profiles.save(interaction.guild_id, player.id, profile)
        await interaction.response.send_message("Профиль обновлён.", ephemeral=True)

    @profile_group.command(name="remove", description="Удалить необязательную запись (владелец сервера)")
    @app_commands.choices(section=[app_commands.Choice(name=s, value=s) for s in profiles.SECTIONS])
    async def remove_entry(interaction: discord.Interaction, player: discord.Member,
                           section: app_commands.Choice[str], parameter: str):
        if not await owner_only(interaction):
            return
        profile = profiles.load(interaction.guild_id, player.id)
        if profile is None:
            await interaction.response.send_message("Профиль не найден.", ephemeral=True)
            return
        key = parameter.strip()
        if (section.value == "Записи" and key.casefold() == "сегодня") or (section.value == "Доходы / расходы" and key.casefold() == "итог"):
            await interaction.response.send_message("Эту обязательную запись удалить нельзя.", ephemeral=True)
            return
        if key not in profile[section.value]:
            await interaction.response.send_message("Запись не найдена.", ephemeral=True)
            return
        del profile[section.value][key]
        profiles.save(interaction.guild_id, player.id, profile)
        await interaction.response.send_message("Запись удалена.", ephemeral=True)

    async def show_profile_section(interaction, player_id, section):
        profile = profiles.load(interaction.guild_id, player_id)
        if profile is None:
            await interaction.response.send_message("Профиль не найден.", ephemeral=True)
            return
        title = f"Профиль: {profile['имя']}\n{section}"
        if section in ("Знания и навыки", "Контакты"):
            lines = []
            for key, value in profile[section].items():
                if section == "Знания и навыки" and isinstance(value, dict):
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
            pages = table_render.format_section(profile, section, profiles.total(profile))
            messages = [f"```\n{page}\n```" for page in pages]
        await interaction.response.send_message(f"{title}\n{messages[0]}", ephemeral=True, allowed_mentions=discord.AllowedMentions.none())
        for message in messages[1:]:
            await interaction.followup.send(message, ephemeral=True, allowed_mentions=discord.AllowedMentions.none())

    class ProfileView(discord.ui.View):
        def __init__(self, player_id):
            super().__init__(timeout=600)
            self.player_id = player_id
            select = discord.ui.Select(
                placeholder="Выберите раздел профиля",
                options=[discord.SelectOption(label=section, value=section) for section in ("Статы", *profiles.SECTIONS)],
            )
            select.callback = self.show_section
            self.add_item(select)

        async def show_section(self, interaction):
            await show_profile_section(interaction, self.player_id, self.children[0].values[0])

    @profile_group.command(name="view", description="Посмотреть свой профиль или профиль другого игрока")
    async def view_profile(interaction: discord.Interaction, player: discord.Member = None):
        player = player or interaction.user
        profile = profiles.load(interaction.guild_id, player.id)
        if profile is None:
            await interaction.response.send_message("Профиль не найден.", ephemeral=True)
            return
        await interaction.response.send_message(
            f"Профиль: {profile['имя']}\nВыберите раздел:",
            view=ProfileView(player.id), ephemeral=True, allowed_mentions=discord.AllowedMentions.none(),
        )

    bot.tree.add_command(profile_group)

    class ProfileForm(discord.ui.Modal):
        def __init__(self, action, player, section=None):
            super().__init__(title={"create": "Создать профиль", "set": "Изменить запись", "remove": "Удалить запись"}[action])
            self.action, self.player, self.section = action, player, section
            if action == "create":
                self.name_input = discord.ui.TextInput(label="Имя персонажа", max_length=100)
                self.today_input = discord.ui.TextInput(label="Сегодня (игровое время)", max_length=500)
                self.stats_input = discord.ui.TextInput(label="6 статов через запятую", placeholder="Телосложение, Движение, Внимание, Мышление, Влияние, Воля")
                for item in (self.name_input, self.today_input, self.stats_input):
                    self.add_item(item)
            else:
                self.parameter_input = discord.ui.TextInput(label="Параметр", max_length=100, default="имя" if section == "Имя" else None)
                self.add_item(self.parameter_input)
                if action == "set":
                    self.value_input = discord.ui.TextInput(label="Значение", max_length=500, style=discord.TextStyle.paragraph)
                    self.add_item(self.value_input)
                    if section == "Знания и навыки":
                        self.rule_input = discord.ui.TextInput(label="Правило броска (необязательно)", placeholder="Например THI+1 или MOV", max_length=40, required=False)
                        self.add_item(self.rule_input)

        async def on_submit(self, interaction):
            if not await owner_only(interaction):
                return
            if self.action == "create":
                try:
                    stats = [int(value.strip()) for value in self.stats_input.value.split(",")]
                    if len(stats) != 6 or any(abs(value) > 10**12 for value in stats):
                        raise ValueError
                except ValueError:
                    await interaction.response.send_message("Укажите шесть целых чисел через запятую (каждое от -1000000000000 до 1000000000000).", ephemeral=True)
                    return
                await create_profile.callback(interaction, self.player, self.name_input.value, self.today_input.value, *stats)
            elif self.action == "set":
                rule = self.rule_input.value if self.section == "Знания и навыки" else None
                await set_entry.callback(interaction, self.player, app_commands.Choice(name=self.section, value=self.section), self.parameter_input.value, self.value_input.value, rule)
            else:
                await remove_entry.callback(interaction, self.player, app_commands.Choice(name=self.section, value=self.section), self.parameter_input.value)

    class SectionView(discord.ui.View):
        def __init__(self, action, player):
            super().__init__(timeout=600)
            sections = ("Имя", "Статы", *profiles.SECTIONS) if action == "set" else profiles.SECTIONS
            select = discord.ui.Select(placeholder="Выберите раздел", options=[discord.SelectOption(label=s, value=s) for s in sections])

            async def selected(interaction):
                if await owner_only(interaction):
                    await interaction.response.send_modal(ProfileForm(action, player, select.values[0]))

            select.callback = selected
            self.add_item(select)

    class PlayerView(discord.ui.View):
        def __init__(self, action):
            super().__init__(timeout=600)
            select = discord.ui.UserSelect(placeholder="Выберите игрока")

            async def selected(interaction):
                if action != "view" and not await owner_only(interaction):
                    return
                player = select.values[0]
                if action == "view":
                    await view_profile.callback(interaction, player)
                elif action == "create":
                    await interaction.response.send_modal(ProfileForm(action, player))
                else:
                    await interaction.response.send_message("Выберите раздел профиля:", view=SectionView(action, player), ephemeral=True)

            select.callback = selected
            self.add_item(select)

    class RollView(discord.ui.View):
        def __init__(self, player_id, action, choices):
            super().__init__(timeout=600)
            self.player_id, self.action, self.choices = player_id, action, choices
            self.page = 0
            self.build()

        def build(self):
            self.clear_items()
            start = self.page * 25
            names = self.choices[start:start + 25]
            select = discord.ui.Select(
                placeholder="Выберите навык" if self.action == "skill" else "Выберите стат",
                options=[discord.SelectOption(label=name[:100], value=str(start + index)) for index, name in enumerate(names)],
                row=0,
            )

            async def selected(interaction):
                if interaction.user.id != self.player_id:
                    await interaction.response.send_message("Это меню принадлежит другому игроку.", ephemeral=True)
                    return
                profile = profiles.load(interaction.guild_id, self.player_id)
                if profile is None:
                    await interaction.response.send_message("Профиль не найден.", ephemeral=True)
                    return
                name = self.choices[int(select.values[0])]
                try:
                    if self.action == "skill":
                        stat, base, modifier, rule = dice.skill_pool(profile, name)
                        description = f"{stat}: {base} + модификатор: {modifier} ({rule})"
                        action_name = f"проверка навыка «{discord.utils.escape_markdown(name)}»"
                    else:
                        stat, base, modifier = name, int(profile["Статы"][name]), 0
                        description = f"{stat}: {base}"
                        action_name = f"бросок стата «{stat}»"
                    results, successes = dice.roll_pool(base + modifier)
                except (ValueError, KeyError, TypeError) as error:
                    await interaction.response.send_message(f"Не удалось выполнить бросок: {error}", ephemeral=True)
                    return
                player_name = discord.utils.escape_markdown(interaction.user.display_name)
                text = (f"🎲 **{player_name}** — {action_name}\n{description}\n"
                        f"Выпало: **{', '.join(map(str, results))}**\nУспехов: **{successes}**")
                await interaction.response.send_message(text, allowed_mentions=discord.AllowedMentions.none())

            select.callback = selected
            self.add_item(select)
            if len(self.choices) > 25:
                for label, direction, disabled in (("← Назад", -1, self.page == 0), ("Далее →", 1, start + 25 >= len(self.choices))):
                    button = discord.ui.Button(label=label, disabled=disabled, row=1)

                    async def turn(interaction, direction=direction):
                        if interaction.user.id != self.player_id:
                            await interaction.response.send_message("Это меню принадлежит другому игроку.", ephemeral=True)
                            return
                        self.page += direction
                        self.build()
                        await interaction.response.edit_message(view=self)

                    button.callback = turn
                    self.add_item(button)

    async def open_roll(interaction, action):
        profile = profiles.load(interaction.guild_id, interaction.user.id)
        if profile is None:
            await interaction.response.send_message("Сначала владелец сервера должен создать вам профиль.", ephemeral=True)
            return
        choices = list(profile["Знания и навыки"]) if action == "skill" else list(profiles.STATS)
        if not choices:
            await interaction.response.send_message("В профиле пока нет навыков.", ephemeral=True)
            return
        await interaction.response.send_message("Выберите навык:" if action == "skill" else "Выберите стат:",
                                                view=RollView(interaction.user.id, action, choices), ephemeral=True)

    class MenuView(discord.ui.View):
        def __init__(self, owner, player_id):
            super().__init__(timeout=600)
            if not owner:
                for item in list(self.children):
                    self.remove_item(item)
            for index, section in enumerate(("Статы", *profiles.SECTIONS)):
                button = discord.ui.Button(label=section, style=discord.ButtonStyle.primary, row=index // 4)

                async def selected(interaction, section=section):
                    await show_profile_section(interaction, player_id, section)

                button.callback = selected
                self.add_item(button)

            for label, action in (("Проверка навыка", "skill"), ("Бросок стата", "stat")):
                button = discord.ui.Button(label=label, style=discord.ButtonStyle.success, row=3)

                async def roll_selected(interaction, action=action):
                    await open_roll(interaction, action)

                button.callback = roll_selected
                self.add_item(button)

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
        profile = profiles.load(interaction.guild_id, interaction.user.id)
        title = f"Профиль: {profile['имя']}\nВыберите раздел:" if profile else "Ваш профиль ещё не создан. Выберите раздел или обратитесь к владельцу сервера."
        await interaction.response.send_message(title, view=MenuView(interaction.user.id == interaction.guild.owner_id, interaction.user.id), ephemeral=True, allowed_mentions=discord.AllowedMentions.none())

    bot.run(token, log_handler=None)


if __name__ == "__main__":
    main()
