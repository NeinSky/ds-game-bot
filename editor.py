"""Локальный редактор профилей Discord-бота (Python + Tkinter)."""

import copy
import json
import tkinter as tk
from tkinter import messagebox, ttk

import profiles
import rulesets

COLORS = {
    "background": "#f5f3f9", "surface": "#ffffff", "line": "#dedbe7",
    "ink": "#29243a", "muted": "#777085", "accent": "#7451a6",
    "accent_dark": "#5c398d", "stripe": "#faf9fc", "header": "#efebf6",
}


class ProfileEditor:
    def __init__(self, root):
        self.root = root
        self.root.title("Редактор профилей")
        self.root.geometry("1180x780")
        self.root.minsize(760, 500)
        self.paths = []
        self.path = None
        self.profile = None
        self.saved_bytes = None
        self.baseline = None
        self.section = None
        self.rows = []
        self.loading = False
        root.configure(background=COLORS["background"])
        self.configure_style()

        masthead = ttk.Frame(root, padding=(20, 18, 20, 6))
        masthead.pack(fill="x")
        ttk.Label(masthead, text="Профили игроков", style="Title.TLabel").pack(anchor="w")
        ttk.Label(masthead, text="Выберите профиль и раздел, чтобы редактировать записи", style="Subtitle.TLabel").pack(anchor="w", pady=(3, 0))

        header = ttk.Frame(root, padding=(20, 12, 20, 8))
        header.pack(fill="x")
        ttk.Label(header, text="Профиль:").pack(side="left")
        self.profile_box = ttk.Combobox(header, state="readonly", width=52)
        self.profile_box.pack(side="left", padx=6, fill="x", expand=True)
        self.profile_box.bind("<<ComboboxSelected>>", self.change_profile)
        ttk.Button(header, text="Обновить список", command=self.refresh_profiles).pack(side="left")
        ttk.Button(header, text="Перечитать профиль", command=self.reload_profile).pack(side="left", padx=(6, 0))

        details = ttk.Frame(root, padding=(20, 0, 20, 14))
        details.pack(fill="x")
        ttk.Label(details, text="Имя персонажа:").pack(side="left")
        self.name = tk.StringVar()
        ttk.Entry(details, textvariable=self.name, width=30).pack(side="left", padx=6)
        ttk.Label(details, text="Раздел:").pack(side="left", padx=(12, 0))
        self.section_box = ttk.Combobox(details, state="readonly", values=("Статы", *profiles.SECTIONS), width=24)
        self.section_box.pack(side="left", padx=6)
        self.section_box.bind("<<ComboboxSelected>>", self.change_section)
        self.total_label = ttk.Label(details, text="", style="Total.TLabel")
        self.total_label.pack(side="left", padx=8)

        container = ttk.Frame(root, padding=(20, 0))
        container.pack(fill="both", expand=True)
        self.canvas = tk.Canvas(container, highlightthickness=1, highlightbackground=COLORS["line"], background=COLORS["surface"])
        scroll = ttk.Scrollbar(container, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        self.table = tk.Frame(self.canvas, background=COLORS["line"])
        self.window = self.canvas.create_window((0, 0), window=self.table, anchor="nw")
        self.table.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(self.window, width=e.width))
        self.canvas.bind_all("<MouseWheel>", self.on_wheel)

        footer = ttk.Frame(root, padding=(20, 14, 20, 18))
        footer.pack(fill="x")
        self.add_button = ttk.Button(footer, text="＋  Добавить запись", command=self.add_row)
        self.add_button.pack(side="left")
        ttk.Button(footer, text="Сохранить изменения", style="Accent.TButton", command=self.save).pack(side="right")
        self.status = tk.StringVar(value="Выберите профиль.")
        ttk.Label(footer, textvariable=self.status, style="Subtitle.TLabel").pack(side="left", padx=12)
        root.protocol("WM_DELETE_WINDOW", self.close)
        self.refresh_profiles()

    @staticmethod
    def configure_style():
        style = ttk.Style()
        style.theme_use("clam")
        style.configure(".", font=("Segoe UI", 10), foreground=COLORS["ink"])
        style.configure("TFrame", background=COLORS["background"])
        style.configure("TLabel", background=COLORS["background"], foreground=COLORS["ink"])
        style.configure("Title.TLabel", font=("Segoe UI", 20, "bold"))
        style.configure("Subtitle.TLabel", foreground=COLORS["muted"], font=("Segoe UI", 9))
        style.configure("Total.TLabel", foreground=COLORS["accent_dark"], font=("Segoe UI", 10, "bold"))
        style.configure("TButton", padding=(10, 6), background=COLORS["surface"], bordercolor=COLORS["line"], relief="flat")
        style.map("TButton", background=[("active", COLORS["header"]), ("disabled", COLORS["background"])])
        style.configure("Accent.TButton", padding=(16, 8), background=COLORS["accent"], foreground="white", bordercolor=COLORS["accent"])
        style.map("Accent.TButton", background=[("active", COLORS["accent_dark"])], foreground=[("active", "white")])
        style.configure("TEntry", padding=5, fieldbackground=COLORS["surface"], bordercolor=COLORS["line"])
        style.configure("TCombobox", padding=5, fieldbackground=COLORS["surface"], background=COLORS["surface"], bordercolor=COLORS["line"], arrowcolor=COLORS["accent"])
        style.map("TCombobox", fieldbackground=[("readonly", COLORS["surface"])])

    def on_wheel(self, event):
        if self.root.winfo_containing(event.x_root, event.y_root) is not None:
            self.canvas.yview_scroll(-int(event.delta / 120), "units")

    def refresh_profiles(self):
        paths, labels = [], []
        paths_on_disk = list(profiles.ROOT.glob("*/*.json")) + [p for p in profiles.ROOT.glob("*/*/*.json") if p.stem != "selection"]
        for path in sorted(paths_on_disk):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                nested = path.parent.parent != profiles.ROOT
                guild_id = path.parent.parent.name if nested else path.parent.name
                user_id = path.parent.name if nested else path.stem
                ruleset_name = rulesets.get(profiles.ruleset_id(data)).name
                identity = path.stem[:8] if nested else "legacy"
                label = f"{data.get('имя', '(без имени)')} · {ruleset_name} · {identity} — сервер {guild_id}, игрок {user_id}"
            except (OSError, ValueError, AttributeError):
                label = f"Ошибка чтения — сервер {path.parent.name}, игрок {path.stem}"
            paths.append(path)
            labels.append(label)
        self.paths = paths
        self.profile_box["values"] = labels
        if self.path in paths:
            self.profile_box.current(paths.index(self.path))
        else:
            self.profile_box.set("")
        if not paths:
            self.status.set("Профили не найдены. Сначала создайте профиль в Discord.")

    def current_raw(self):
        return (self.name.get(), [(row["key"].get(), row["value"].get("1.0", "end-1c"), row["rule"].get() if row["rule"] else None) for row in self.rows])

    @property
    def kind(self):
        return dict(self.ruleset.sections)[self.section]

    def discard_ok(self):
        return self.baseline is None or self.current_raw() == self.baseline or messagebox.askyesno("Несохранённые изменения", "Отбросить несохранённые изменения?")

    def reload_profile(self):
        if self.path in self.paths:
            self.change_profile(force=True)

    def change_profile(self, event=None, force=False):
        index = self.profile_box.current()
        if index < 0:
            return
        path = self.paths[index]
        if path == self.path and not force:
            return
        if not self.discard_ok():
            if self.path in self.paths:
                self.profile_box.current(self.paths.index(self.path))
            return
        try:
            raw = path.read_bytes()
            data = json.loads(raw.decode("utf-8"))
            ruleset = rulesets.get(profiles.ruleset_id(data))
            if not isinstance(data, dict) or not all(isinstance(data.get(s), dict) for s, _ in ruleset.sections):
                raise ValueError("Не найдены разделы профиля")
            normalize = getattr(ruleset, "normalize_profile", None)
            if normalize:
                data = normalize(data)
        except (OSError, ValueError) as error:
            messagebox.showerror("Ошибка загрузки", str(error))
            if self.path in self.paths:
                self.profile_box.current(self.paths.index(self.path))
            else:
                self.profile_box.set("")
            return
        self.path, self.saved_bytes, self.profile, self.ruleset = path, raw, data, ruleset
        self.name.set(data.get("имя", ""))
        self.section_box["values"] = [section for section, _ in ruleset.sections]
        self.section = ruleset.sections[0][0]
        self.section_box.set(self.section)
        self.render()
        self.status.set("Профиль загружен.")

    def change_section(self, event=None):
        new_section = self.section_box.get()
        if self.profile is None:
            self.section_box.set("")
            return
        if new_section == self.section:
            return
        if not self.discard_ok():
            self.section_box.set(self.section)
            return
        self.name.set(self.profile.get("имя", ""))
        self.section = new_section
        self.render()

    def render(self):
        for child in self.table.winfo_children():
            child.destroy()
        self.rows = []
        if self.profile is None:
            return
        for col, title in enumerate(("#", "ПАРАМЕТР", "ЗНАЧЕНИЕ", "ПРАВИЛО" if self.kind == "skills" else "", "ДЕЙСТВИЯ")):
            tk.Label(self.table, text=title, anchor="w", padx=10, pady=9, background=COLORS["header"], foreground=COLORS["muted"], font=("Segoe UI", 9, "bold")).grid(row=0, column=col, sticky="nsew", padx=(0, 1), pady=(0, 1))
        self.table.columnconfigure(1, weight=2, uniform="fields")
        self.table.columnconfigure(2, weight=5, uniform="fields")
        self.table.columnconfigure(3, weight=0, minsize=115 if self.kind == "skills" else 0)
        for key, value in self.profile[self.section].items():
            self.add_row(key, value, rerender=False)
        self.regrid()
        self.add_button.configure(state="disabled" if self.kind == "stats" else "normal")
        self.update_total()
        self.baseline = self.current_raw()

    def add_row(self, key="", value="", rerender=True):
        if self.profile is None or (self.kind == "stats" and rerender):
            return
        if isinstance(value, dict):
            rule, value = value.get("правило") or "", value.get("описание", "")
        else:
            rule = ""
        key_var = tk.StringVar(value=key)
        cell_options = {"font": ("Segoe UI", 10), "foreground": COLORS["ink"], "relief": "flat", "highlightthickness": 1, "highlightbackground": COLORS["surface"], "highlightcolor": COLORS["accent"], "insertbackground": COLORS["accent_dark"]}
        entry = tk.Entry(self.table, textvariable=key_var, readonlybackground=COLORS["stripe"], **cell_options)
        text = tk.Text(self.table, height=3, wrap="word", undo=True, padx=9, pady=8, **cell_options)
        text.insert("1.0", str(value))
        self.resize_text(text)
        rule_entry = tk.Entry(self.table, width=12, **cell_options) if self.kind == "skills" else None
        if rule_entry:
            rule_entry.insert(0, rule)
        row = {"key": key_var, "entry": entry, "value": text, "rule": rule_entry, "original": key,
               "number": tk.Label(self.table, font=("Segoe UI", 9), foreground=COLORS["muted"], width=4),
               "buttons": tk.Frame(self.table, background=COLORS["surface"])}
        if self.kind == "stats" or (self.kind == "journal" and key == "сегодня"):
            entry.configure(state="readonly")
        for label, command in (("↑", lambda: self.move(row, -1)), ("↓", lambda: self.move(row, 1)), ("Удалить", lambda: self.delete(row))):
            tk.Button(row["buttons"], text=label, width=7 if label == "Удалить" else 3, command=command,
                      font=("Segoe UI", 9), relief="flat", borderwidth=0, background=COLORS["surface"],
                      foreground=COLORS["accent_dark"], activebackground=COLORS["header"], cursor="hand2").pack(side="left", pady=5)
        text.bind("<KeyRelease>", lambda e: (self.resize_text(text), self.update_total()))
        self.rows.append(row)
        if rerender:
            self.regrid()
            self.canvas.yview_moveto(1)

    def regrid(self):
        for index, row in enumerate(self.rows, 1):
            background = COLORS["surface"] if index % 2 else COLORS["stripe"]
            row["number"].configure(text=str(index), background=background)
            row["number"].grid(row=index, column=0, sticky="nsew", padx=(0, 1), pady=(0, 1))
            row["entry"].configure(background=background, highlightbackground=background)
            row["value"].configure(background=background, highlightbackground=background)
            row["entry"].grid(row=index, column=1, sticky="nsew", padx=(0, 1), pady=(0, 1), ipady=8, ipadx=8)
            row["value"].grid(row=index, column=2, sticky="nsew", padx=(0, 1), pady=(0, 1))
            if row["rule"]:
                row["rule"].configure(background=background, highlightbackground=background)
                row["rule"].grid(row=index, column=3, sticky="nsew", padx=(0, 1), pady=(0, 1), ipadx=6)
            row["buttons"].configure(background=background)
            for button in row["buttons"].winfo_children():
                button.configure(background=background)
            row["buttons"].grid(row=index, column=4, sticky="nsew", padx=(0, 1), pady=(0, 1))

    @staticmethod
    def resize_text(widget):
        value = widget.get("1.0", "end-1c")
        lines = sum(max(1, (len(line) + 59) // 60) for line in value.split("\n"))
        widget.configure(height=max(3, lines))

    def delete(self, row):
        if self.kind == "stats" or (self.kind == "journal" and row["original"] == "сегодня"):
            messagebox.showinfo("Обязательная запись", "Эту запись удалить нельзя.")
            return
        self.rows.remove(row)
        for widget in (row["number"], row["entry"], row["value"], row["rule"], row["buttons"]):
            if widget:
                widget.destroy()
        self.regrid()
        self.update_total()

    def move(self, row, direction):
        index = self.rows.index(row)
        target = index + direction
        if not 0 <= target < len(self.rows):
            return
        if self.kind == "journal" and (row["original"] == "сегодня" or self.rows[target]["original"] == "сегодня"):
            return
        self.rows[index], self.rows[target] = self.rows[target], self.rows[index]
        self.regrid()

    def update_total(self):
        if self.kind != "total":
            self.total_label.config(text="")
            return
        try:
            total = sum(int(row["value"].get("1.0", "end-1c").strip()) for row in self.rows)
            self.total_label.config(text=f"Итог: {total}")
        except ValueError:
            self.total_label.config(text="Итог: проверьте числа")

    def collect(self):
        name = self.name.get().strip()
        if not name or len(name) > 100:
            raise ValueError("Имя обязательно и должно быть не длиннее 100 символов.")
        entries = {}
        for row in self.rows:
            key, value = row["key"].get().strip(), row["value"].get("1.0", "end-1c").strip()
            if not key or len(key) > 100 or not value or len(value) > 500:
                raise ValueError("Название и значение каждой записи обязательны: до 100 и 500 символов соответственно.")
            if key in entries:
                raise ValueError(f"Запись «{key}» встречается дважды.")
            if self.kind == "journal" and key.casefold() == "сегодня" and row["original"] != "сегодня":
                raise ValueError("Запись «сегодня» уже существует.")
            if self.kind == "total" and key.casefold() == "итог":
                raise ValueError("Итог вычисляется автоматически.")
            if self.kind in ("stats", "total"):
                try:
                    value = int(value)
                    if abs(value) > 10**12:
                        raise ValueError
                except ValueError:
                    raise ValueError(f"Значение «{key}» должно быть целым числом от -1000000000000 до 1000000000000.") from None
                if self.kind == "stats":
                    getattr(self.ruleset, "validate_stat", lambda name, value: None)(key, value)
            if self.kind == "skills":
                rule = getattr(self.ruleset, "normalize_roll_rule", str.strip)(row["rule"].get())
                if rule and not self.ruleset.valid_roll_rule(rule):
                    raise ValueError(f"Неверное правило броска для «{key}» в этом рулсете.")
                value = {"описание": value, "правило": rule or None}
            entries[key] = value
        if self.kind == "stats" and set(entries) != set(self.profile[self.section]):
            raise ValueError("Профиль должен содержать все шесть статов.")
        if self.kind == "journal" and (not entries or next(iter(entries)) != "сегодня"):
            raise ValueError("Первая запись должна называться «сегодня».")
        return name, entries

    def save(self):
        if self.profile is None:
            return
        try:
            name, entries = self.collect()
            if self.path.read_bytes() != self.saved_bytes:
                messagebox.showwarning("Профиль изменился", "Файл изменился после открытия. Чтобы не потерять изменения, сохранение отменено. Скопируйте несохранённый текст, затем нажмите «Перечитать профиль».")
                return
            updated = copy.deepcopy(self.profile)
            updated["имя"] = name
            updated[self.section] = entries
            profiles._write_json(self.path, updated)
            self.saved_bytes = self.path.read_bytes()
            self.profile = updated
            self.render()
            self.refresh_profiles()
            self.status.set("Изменения сохранены.")
        except (ValueError, OSError) as error:
            messagebox.showerror("Не удалось сохранить", str(error))

    def close(self):
        if self.discard_ok():
            self.root.destroy()


def main():
    root = tk.Tk()
    ProfileEditor(root)
    root.mainloop()


if __name__ == "__main__":
    main()
