"""Tkinter launcher window: player name, map, difficulty, leaderboard,
achievements, lifetime stats, and "Continue saved game".

Clicking PLAY hides this window and opens the pygame game window.
When the game ends, the score and profile are saved and this window comes back.
"""
import tkinter as tk
from tkinter import messagebox, ttk

import pygame

from audio_manager import AudioManager
from exceptions import CorruptedSaveError, InvalidPlayerNameError, LevelFileError
from models import (ACHIEVEMENTS, DIFFICULTIES, ENEMY_TYPES, GameState,
                    ScoreEntry, validate_player_name)

BG = "#141927"
PANEL = "#1f2639"
ACCENT = "#ffcc40"
TEXT = "#e8e9f2"
MUTED = "#8b94ae"

HOW_TO_PLAY = """Stop the monsters before they reach your castle!

ENEMIES come in 3 categories:
  - Tier I   Skeleton:   weak, but sprints now and then
  - Tier II  Demon:      armoured and heals itself
  - Tier III Dread Lord: very tough, resists ice, stuns towers
                         and raises Skeletons from the ground!

TOWERS (keys 1-4, then click free ground)
  - Arrow  ($50): fast, 15% chance of a double-damage CRIT
  - Cannon ($90): slow, splash damage
  - Ice    ($70): slows enemies down
  - Laser  ($150): rapid piercing energy beam

DYNAMIC WAVE ZONES
  Each wave takes place in a new location with its own maze,
  terrain style, and enemy movement pattern! When advancing to a
  new zone, previous towers are refunded at 100% value.

SELECTED TOWER:  U = upgrade,  S = sell,
  T = change target (First / Last / Strongest / Closest)

SPELLS
  Q = Meteor ($60): aim and click, huge damage in an area
  W = Freeze ($40): slows every enemy on the map

MONEY  You get a bonus after each wave, plus 5% interest
       on the coins you saved (max 25).

OTHER  SPACE = next wave,  F = speed (1x/2x/3x),  P = pause,
       R = restart,  M = mute,  F10 = settings,  F11 = fullscreen,
       F5 = save (between waves),  Esc = cancel / quit."""


class LauncherApp:
    def __init__(self, root, data_manager):
        self.root = root
        self.dm = data_manager
        self.levels = []
        self.waves = []
        root.title("Tower Defense - Launcher")
        root.geometry("660x760")
        root.configure(bg=BG)
        root.resizable(False, False)

        self.name_var = tk.StringVar()
        self.diff_var = tk.StringVar(value="Normal")
        self.status_var = tk.StringVar()

        self._setup_style()
        self._build_header()
        self._build_form()
        ttk.Label(root, textvariable=self.status_var, style="Muted.TLabel").pack(side="bottom", pady=6)
        self._build_tabs()

        self._load_game_data()
        self._load_settings()
        self.refresh_all()
        self.name_var.trace_add("write", lambda *_: self.refresh_player_tabs())
        self._animate_header()

        self.audio = AudioManager()
        self.audio.play_music("data/menu_theme.mp3")

    # ----- layout ------------------------------------------------------------
    def _setup_style(self):
        style = ttk.Style()
        style.theme_use("clam")
        style.configure("TFrame", background=BG)
        style.configure("Panel.TFrame", background=PANEL)
        style.configure("TLabel", background=BG, foreground=TEXT, font=("Segoe UI", 11))
        style.configure("Panel.TLabel", background=PANEL, foreground=TEXT, font=("Segoe UI", 11))
        style.configure("Big.TLabel", background=PANEL, foreground=ACCENT, font=("Segoe UI", 20, "bold"))
        style.configure("Small.TLabel", background=PANEL, foreground=MUTED, font=("Segoe UI", 9))
        style.configure("Muted.TLabel", background=BG, foreground=MUTED, font=("Segoe UI", 9))
        style.configure("TRadiobutton", background=BG, foreground=TEXT, font=("Segoe UI", 11))
        style.map("TRadiobutton", background=[("active", BG)])
        style.configure("TButton", background=PANEL, foreground=TEXT, font=("Segoe UI", 10, "bold"),
                        borderwidth=0, padding=8)
        style.map("TButton", background=[("active", "#2d3653"), ("disabled", "#191e2c")],
                  foreground=[("disabled", "#555c70")])
        style.configure("Play.TButton", background=ACCENT, foreground="#1a1a1a",
                        font=("Segoe UI", 15, "bold"), padding=12)
        style.map("Play.TButton", background=[("active", "#ffd966"), ("disabled", "#555")])
        style.configure("Treeview", background=PANEL, fieldbackground=PANEL, foreground=TEXT,
                        rowheight=26, font=("Segoe UI", 10), borderwidth=0)
        style.configure("Treeview.Heading", background="#2a3250", foreground=ACCENT,
                        font=("Segoe UI", 10, "bold"))
        style.map("Treeview", background=[("selected", "#3a4670")])
        style.configure("TCombobox", fieldbackground=PANEL, background=PANEL, foreground=TEXT,
                        arrowcolor=ACCENT)
        style.map("TCombobox", fieldbackground=[("readonly", PANEL)], foreground=[("readonly", TEXT)],
                  selectbackground=[("readonly", PANEL)], selectforeground=[("readonly", TEXT)])
        style.configure("TEntry", fieldbackground=PANEL, foreground=TEXT, insertcolor=TEXT)
        style.configure("TNotebook", background=BG, borderwidth=0)
        style.configure("TNotebook.Tab", background=PANEL, foreground=MUTED, padding=(14, 6),
                        font=("Segoe UI", 10, "bold"))
        style.map("TNotebook.Tab", background=[("selected", "#2a3250")], foreground=[("selected", ACCENT)])

    def _build_header(self):
        self.canvas = tk.Canvas(self.root, width=660, height=140, bg=BG, highlightthickness=0)
        self.canvas.pack()
        top, bottom = (40, 30, 90), (20, 25, 39)
        for i in range(140):
            t = i / 139
            color = "#%02x%02x%02x" % tuple(int(top[k] + (bottom[k] - top[k]) * t) for k in range(3))
            self.canvas.create_line(0, i, 660, i, fill=color)
        self.canvas.create_rectangle(0, 104, 660, 128, fill="#d8bc86", outline="#a8885a", width=2)
        self.canvas.create_text(333, 44, text="TOWER DEFENSE", fill="#000000", font=("Segoe UI", 32, "bold"))
        self.canvas.create_text(330, 41, text="TOWER DEFENSE", fill=ACCENT, font=("Segoe UI", 32, "bold"))
        self.canvas.create_text(330, 82, text="Defend the castle. Build. Upgrade. Survive.",
                                fill=TEXT, font=("Segoe UI", 11))
        self.marchers = []
        colors = ["#ece6d0", "#ece6d0", "#c42c28", "#ece6d0", "#5a2a8a"]
        for i, color in enumerate(colors):
            r = {"#ece6d0": 8, "#c42c28": 10}.get(color, 12)
            item = self.canvas.create_oval(0, 0, r * 2, r * 2, fill=color, outline="#222")
            self.marchers.append([item, -60 - i * 130, r, 1.4 + (i % 3) * 0.4])
        self.header_tick = 0

    def _animate_header(self):
        self.header_tick += 1
        for m in self.marchers:
            item, x, r, speed = m
            x += speed
            if x > 700:
                x = -40
            m[1] = x
            bob = abs(((self.header_tick * speed * 4) % 20) - 10) / 3
            self.canvas.coords(item, x - r, 116 - r - bob, x + r, 116 + r - bob)
        self.root.after(33, self._animate_header)

    def _build_form(self):
        form = ttk.Frame(self.root, padding=(30, 10, 30, 4))
        form.pack(fill="x")
        ttk.Label(form, text="Player name").grid(row=0, column=0, sticky="w", pady=5)
        self.name_entry = ttk.Entry(form, textvariable=self.name_var, width=28, font=("Segoe UI", 11))
        self.name_entry.grid(row=0, column=1, columnspan=3, sticky="w", pady=5)

        ttk.Label(form, text="Map").grid(row=1, column=0, sticky="w", pady=5)
        self.map_combo = ttk.Combobox(form, state="readonly", width=26, font=("Segoe UI", 11))
        self.map_combo.grid(row=1, column=1, columnspan=3, sticky="w", pady=5)

        ttk.Label(form, text="Difficulty").grid(row=2, column=0, sticky="w", pady=5)
        for i, name in enumerate(DIFFICULTIES):
            ttk.Radiobutton(form, text=name, value=name, variable=self.diff_var).grid(
                row=2, column=1 + i, sticky="w", padx=(0, 14))

        buttons = ttk.Frame(self.root, padding=(30, 4))
        buttons.pack(fill="x")
        self.play_btn = ttk.Button(buttons, text="PLAY", style="Play.TButton", command=self.on_play)
        self.play_btn.pack(side="left", fill="x", expand=True)
        self.continue_btn = ttk.Button(buttons, text="Continue", command=self.on_continue)
        self.continue_btn.pack(side="left", padx=(10, 0))
        ttk.Button(buttons, text="How to play", command=self.show_help).pack(side="left", padx=(10, 0))
        self.root.bind("<Return>", lambda _e: self.on_play())

    def _build_tabs(self):
        self.tabs = ttk.Notebook(self.root)
        self.tabs.pack(fill="both", expand=True, padx=30, pady=(12, 0))

        # Leaderboard
        frame = ttk.Frame(self.tabs, padding=(0, 8, 0, 0))
        columns = ("rank", "player", "score", "map", "mode", "result")
        self.tree = ttk.Treeview(frame, columns=columns, show="headings", height=9)
        widths = {"rank": 40, "player": 130, "score": 80, "map": 140, "mode": 80, "result": 90}
        for col in columns:
            self.tree.heading(col, text=col.title() if col != "rank" else "#")
            self.tree.column(col, width=widths[col], anchor="center")
        self.tree.tag_configure("gold", foreground=ACCENT)
        self.tree.pack(fill="both", expand=True)
        self.tabs.add(frame, text="Leaderboard")

        # Achievements
        frame = ttk.Frame(self.tabs, padding=(0, 8, 0, 0))
        self.ach_title = ttk.Label(frame, text="", style="Muted.TLabel")
        self.ach_title.pack(anchor="w", pady=(0, 4))
        self.ach_tree = ttk.Treeview(frame, columns=("done", "title", "goal"), show="headings", height=8)
        for col, text, width, anchor in (("done", "", 40, "center"), ("title", "Achievement", 150, "w"),
                                         ("goal", "How to unlock", 360, "w")):
            self.ach_tree.heading(col, text=text)
            self.ach_tree.column(col, width=width, anchor=anchor)
        self.ach_tree.tag_configure("done", foreground=ACCENT)
        self.ach_tree.tag_configure("locked", foreground=MUTED)
        self.ach_tree.pack(fill="both", expand=True)
        self.tabs.add(frame, text="Achievements")

        # Lifetime stats
        frame = ttk.Frame(self.tabs, padding=(0, 8, 0, 0))
        self.stats_title = ttk.Label(frame, text="", style="Muted.TLabel")
        self.stats_title.pack(anchor="w", pady=(0, 6))
        grid = ttk.Frame(frame)
        grid.pack(fill="both", expand=True)
        self.stat_values = {}
        cards = [("games", "Games played"), ("wins", "Wins"), ("win_rate", "Win rate"),
                 ("best", "Best score"), ("skeleton", "Skeletons defeated"), ("demon", "Demons defeated"),
                 ("dreadlord", "Dread Lords defeated"), ("spells", "Spells cast"), ("towers", "Towers built")]
        for i, (key, label) in enumerate(cards):
            card = ttk.Frame(grid, style="Panel.TFrame", padding=(12, 8))
            card.grid(row=i // 3, column=i % 3, sticky="nsew", padx=4, pady=4)
            value = ttk.Label(card, text="0", style="Big.TLabel")
            value.pack(anchor="w")
            ttk.Label(card, text=label, style="Small.TLabel").pack(anchor="w")
            self.stat_values[key] = value
        for c in range(3):
            grid.columnconfigure(c, weight=1)
        self.tabs.add(frame, text="My Stats")

    # ----- data --------------------------------------------------------------
    def _load_game_data(self):
        try:
            self.levels = self.dm.load_levels()
            self.waves = self.dm.load_waves()
        except LevelFileError as err:
            messagebox.showerror("Game data problem", f"{err}\n\nThe game can't start until this is fixed.")
            self.play_btn.state(["disabled"])
            self.status_var.set("Game data could not be loaded.")
        else:
            self.map_combo["values"] = [lvl.name for lvl in self.levels]
            self.map_combo.current(0)
            self.status_var.set(f"Loaded {len(self.levels)} maps and {len(self.waves)} waves.")

    def _load_settings(self):
        settings = self.dm.load_settings()
        self.name_var.set(settings.get("player", ""))
        if settings.get("difficulty") in DIFFICULTIES:
            self.diff_var.set(settings["difficulty"])
        index = settings.get("map_index", 0)
        if self.levels and isinstance(index, int) and 0 <= index < len(self.levels):
            self.map_combo.current(index)

    def refresh_all(self):
        self.refresh_leaderboard()
        self.refresh_player_tabs()
        self._refresh_continue()

    def _refresh_continue(self):
        if self.dm.has_saved_game() and self.levels:
            self.continue_btn.state(["!disabled"])
        else:
            self.continue_btn.state(["disabled"])

    def refresh_leaderboard(self):
        self.tree.delete(*self.tree.get_children())
        for rank, entry in enumerate(self.dm.load_leaderboard(), start=1):
            tags = ("gold",) if rank == 1 else ()
            self.tree.insert("", "end", tags=tags, values=(rank, entry.player, entry.score,
                                                           entry.map_name, entry.difficulty, entry.result))

    def refresh_player_tabs(self):
        name = self.name_var.get().strip() or "Guest"
        profile = self.dm.load_profile(name)
        unlocked = len(profile.achievements)
        self.ach_title.config(text=f"{name}: {unlocked} of {len(ACHIEVEMENTS)} unlocked")
        self.ach_tree.delete(*self.ach_tree.get_children())
        for ach in ACHIEVEMENTS:
            done = ach.key in profile.achievements
            self.ach_tree.insert("", "end", tags=("done" if done else "locked",),
                                 values=("★" if done else "·", ach.title, ach.description))
        self.stats_title.config(text=f"Lifetime statistics for {name}")
        values = {"games": profile.games, "wins": profile.wins, "win_rate": f"{profile.win_rate:.0f}%",
                  "best": profile.best_score, "spells": profile.spells_cast, "towers": profile.towers_built}
        values.update({kind: profile.total_kills(kind) for kind in ENEMY_TYPES})
        for key, label in self.stat_values.items():
            label.config(text=str(values[key]))

    # ----- actions -------------------------------------------------------------
    def show_help(self):
        messagebox.showinfo("How to play", HOW_TO_PLAY)

    def on_play(self):
        if not self.levels:
            return
        try:
            name = validate_player_name(self.name_var.get())
        except InvalidPlayerNameError as err:
            messagebox.showerror("Invalid name", str(err))
            self.name_entry.focus_set()
            return
        if self.dm.has_saved_game() and not messagebox.askyesno(
                "Saved game found", "Starting a new game will delete your saved game.\n\nContinue?"):
            return
        level_index = self.map_combo.current()
        difficulty = self.diff_var.get()
        try:
            self.dm.save_settings({"player": name, "difficulty": difficulty, "map_index": level_index})
        except OSError:
            pass                         # settings are optional; never block the game for them
        self.dm.delete_saved_game()
        profile = self.dm.load_profile(name)
        self._launch(GameState(self.levels[level_index], self.waves, difficulty, profile), name)

    def on_continue(self):
        try:
            data = self.dm.read_saved_game()
            name = validate_player_name(str(data["player"]))
            state = GameState.from_save_dict(data, self.levels, self.waves, self.dm.load_profile(name))
        except (CorruptedSaveError, InvalidPlayerNameError) as err:
            if messagebox.askyesno("Can't continue", f"{err}\n\nDelete the broken save file?"):
                self.dm.delete_saved_game()
            self._refresh_continue()
            return
        self.name_var.set(name)
        self._launch(state, name)

    def _launch(self, state, name):
        try:
            import game_view            # imported here so the launcher still opens without pygame
        except ImportError:
            messagebox.showerror("pygame missing", "pygame is not installed.\n\nRun:  pip install pygame-ce")
            return

        def save_callback(game_state):
            self.dm.save_game(game_state, name)    # may raise SaveNotAllowedError / OSError

        self.root.withdraw()
        if pygame.mixer.get_init():
            pygame.mixer.music.fadeout(1000)
        game_audio = AudioManager(
            music_volume=self.audio.music_volume,
            sfx_volume=self.audio.sfx_volume,
            is_muted=self.audio.is_muted,
        )
        try:
            result = game_view.run_game(state, name, save_callback, audio=game_audio)
        except Exception as err:         # last safety net: show the error, don't crash the launcher
            messagebox.showerror("Game error", f"Something went wrong:\n{err}")
        else:
            self.audio.music_volume = game_audio.music_volume
            self.audio.is_muted = game_audio.is_muted
            self._after_game(state, name, result)
        finally:
            self.root.deiconify()
            self.root.lift()
            self.refresh_all()
            self.audio.play_music("data/menu_theme.mp3")

    def _after_game(self, state, name, result):
        finished = result["result"] in ("Victory", "Defeat")
        if finished:
            self.dm.delete_saved_game()          # a finished game can't be continued
        played = state.wave_manager.current > 0 or state.kills > 0
        try:
            if played:
                state.profile.record_game(state, result["result"])
                self.dm.save_profile(state.profile)
            if finished or result["score"] > 0:
                entry = ScoreEntry(name, result["score"], state.base_level.name, state.difficulty,
                                   result["waves"], result["result"])
                self.dm.save_score(entry)
        except OSError as err:
            messagebox.showerror("Save failed", f"Could not save your progress:\n{err}")
            return
        if finished:
            title = "Victory!" if result["result"] == "Victory" else "Game over"
            messagebox.showinfo(title, f"{name}: {result['score']} points\n"
                                       f"Enemies defeated: {result['kills']}\n"
                                       f"Achievements: {len(state.profile.achievements)} of {len(ACHIEVEMENTS)}")
