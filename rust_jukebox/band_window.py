"""Window for playing one song together: who plays what, and each friend's command."""
import tkinter as tk
from tkinter import ttk

from . import band
from .midi import INSTRUMENTS, MidiError

DEFAULT = [["Player 1", "Wheelbarrow Piano", "Auto"], ["Player 2", "Plumber's Trumpet", "Auto"],
           ["Player 3", "Sousaphone", "Auto"]]
MOST = 8


class BandWindow(tk.Toplevel):
    def __init__(self, app, song):
        super().__init__(app.root)
        self.app, self.lib, self.song = app, app.lib, song
        lineup = self.lib.bands.get(song.key) or self.lib.config.get("lineup") or DEFAULT
        self.lineup = [list(p) for p in lineup if p[1] in INSTRUMENTS and p[2] in band.ROLES]
        self.title(f"Band: {song.title}")
        self.configure(bg=app.root["bg"])
        self.transient(app.root)
        self.resizable(False, False)
        ttk.Label(self, text=song.title, font=("Segoe UI Semibold", 14), padding=(16, 12, 16, 0)).pack(anchor="w")
        ttk.Label(self, style="Dim.TLabel", padding=(16, 2, 16, 8),
                  text="Everyone copies their own command and starts at the same moment: 3, 2, 1, go!").pack(anchor="w")
        self.table = ttk.Frame(self, padding=(16, 0))
        self.table.pack(fill="x")
        low = ttk.Frame(self, padding=(16, 12, 16, 6))
        low.pack(fill="x")
        self.add_button = ttk.Button(low, text="+ Add player", command=self.add_player)
        self.add_button.pack(side="left")
        ttk.Button(low, text="▶ Hear the band", command=self.hear_all).pack(side="left", padx=6)
        ttk.Button(low, text="■ Stop", command=self.stop).pack(side="left")
        ttk.Button(low, text="Share with friends…", style="Go.TButton",
                   command=self.share).pack(side="right")
        ttk.Button(low, text="Copy list for chat", command=self.copy_list).pack(side="right", padx=6)
        self.status = tk.StringVar()
        ttk.Label(self, textvariable=self.status, style="Dim.TLabel", padding=(16, 0, 16, 12)).pack(anchor="w")
        self.build_rows()
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.geometry(f"+{app.root.winfo_rootx() + 60}+{app.root.winfo_rooty() + 80}")

    def build_rows(self):
        for w in self.table.winfo_children():
            w.destroy()
        for c, text in enumerate(("Player", "Instrument", "Part", "Plays")):
            ttk.Label(self.table, text=text, style="Dim.TLabel").grid(row=0, column=c, sticky="w", padx=(0, 8))
        self.plays, self.vars = [], []
        for i, (player, instrument, role) in enumerate(self.lineup):
            values = [tk.StringVar(self, v) for v in (player, instrument, role)]
            self.vars.append(values)
            name = ttk.Entry(self.table, textvariable=values[0], width=14)
            values[0].trace_add("write", lambda *a, i=i: self.rename(i))
            which = ttk.Combobox(self.table, textvariable=values[1], values=list(INSTRUMENTS), state="readonly", width=18)
            part = ttk.Combobox(self.table, textvariable=values[2], values=band.ROLES, state="readonly", width=9)
            for box in (which, part):
                box.bind("<<ComboboxSelected>>", lambda e, i=i: self.change(i))
            plays = ttk.Label(self.table, width=24)
            self.plays.append(plays)
            for c, w in enumerate((name, which, part, plays)):
                w.grid(row=i + 1, column=c, sticky="w", padx=(0, 8), pady=3)
            for c, (text, action) in enumerate((("▶", self.hear), ("Copy", self.copy_part), ("Copy bind", self.copy_bind),
                                                ("✕", self.remove)), 4):
                b = ttk.Button(self.table, text=text, command=lambda i=i, action=action: action(i))
                if len(text) == 1:
                    b.configure(width=2)
                b.grid(row=i + 1, column=c, padx=(0, 4), pady=3)
        self.add_button.state(["disabled" if len(self.lineup) >= MOST else "!disabled"])
        self.refresh()

    def refresh(self):
        """Split the song again and show what everyone plays."""
        try:
            parts = self.lib.parts(self.song, self.lineup)
        except (OSError, MidiError) as e:
            self.status.set(f"Cannot read this song: {e}")
            return
        for label, (role, notes) in zip(self.plays, parts):
            if notes:
                begin = f", from {int(notes[0].start) // 60}:{int(notes[0].start) % 60:02}" if notes[0].start >= 1 else ""
                label["text"] = f"{role}{begin}"
            else:
                label["text"] = "no drums in this song" if role == "Drums" else "nothing to play"

    def remember(self):
        """Save the lineup for this song, and as the starting point for the next one."""
        self.lib.bands[self.song.key] = [list(p) for p in self.lineup]
        self.lib.config["lineup"] = [list(p) for p in self.lineup]
        self.lib.save_setlist()

    # ---- lineup
    def rename(self, i):
        self.lineup[i][0] = self.vars[i][0].get().strip() or f"Player {i + 1}"
        self.remember()

    def change(self, i):
        self.lineup[i][1:] = [self.vars[i][1].get(), self.vars[i][2].get()]
        self.stop()
        self.remember()
        self.refresh()

    def add_player(self):
        used = {p[1] for p in self.lineup}
        free = [n for n in ("Acoustic Guitar", "Junkyard Drum Kit", "Xylobone", "Shovel Bass", "Pan Flute", *INSTRUMENTS)
                if n not in used and (n != "Junkyard Drum Kit" or self.song.drums)]
        self.lineup.append([f"Player {len(self.lineup) + 1}", (free or ["Acoustic Guitar"])[0], "Auto"])
        self.remember()
        self.build_rows()

    def remove(self, i):
        if len(self.lineup) > 1:
            del self.lineup[i]
            self.stop()
            self.remember()
            self.build_rows()

    # ---- actions
    def play(self, render, what):
        try:
            data = render()
        except (OSError, MidiError) as e:
            self.status.set(f"Cannot read this song: {e}")
            return
        if data and self.app.player.play(data, self.song):
            self.app.player_changed()
            self.status.set(f"Playing {what} (approximate sound).")
        else:
            self.status.set(f"Nothing to hear for {what}.")

    def hear(self, i):
        self.play(lambda: self.lib.render_part(self.song, self.lineup, i), self.lineup[i][0])

    def hear_all(self):
        self.play(lambda: self.lib.band_preview(self.song, self.lineup), "the whole band")

    def stop(self):
        self.app.player.stop()
        self.app.player_changed()

    def command(self, i):
        return f"instruments.playrecording {self.lib.part_name(self.song, self.lineup, i)}"

    def copy_line(self, i, text, hint):
        """Put the player's part in Rust's folder and copy a command for it."""
        self.remember()
        if not self.app.copy_text(lambda: self.lib.install_part(self.song, self.lineup, i), text):
            self.status.set(f"Nothing was copied for {self.lineup[i][0]}.")
            return
        self.status.set(f"Copied: {text}   {hint}")

    def copy_part(self, i):
        self.copy_line(i, self.command(i), "")

    def copy_bind(self, i):
        key = self.app.key_for(self.song)
        if self.app.key_ok(key):
            self.copy_line(i, f"bind {key} {self.command(i)}", f"Paste it once, then press {key.upper()} to start.")

    def copy_list(self):
        try:
            parts = self.lib.parts(self.song, self.lineup)
        except (OSError, MidiError) as e:
            self.status.set(f"Cannot read this song: {e}")
            return
        self.remember()
        lines = [f"{self.song.title}: who plays what",
                 "First open Band on this song in Rust Jukebox and click Copy on your line. That puts your part in "
                 "Rust; the command does not work without it. Then start together: 3, 2, 1, go!"]
        for i, (player, instrument, _) in enumerate(self.lineup):
            if parts[i][1]:
                lines.append(f"{player} ({instrument}, {parts[i][0]}): {self.command(i)}")
        self.clipboard_clear()
        self.clipboard_append("\n".join(lines))
        self.status.set("List copied. Friends must click Copy on their own line in the app before the command works.")

    def share(self):
        self.remember()
        self.app.share([self.song], self)

    def close(self):
        self.stop()
        self.destroy()
