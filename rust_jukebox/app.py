"""Main window: pick a song, copy the command, paste it in Rust's F1 console."""
import ctypes
import os
import queue
import re
import sys
import threading
import tkinter as tk
import traceback
from collections import Counter
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from .band_window import BandWindow
from .library import MY_SONGS, Library, is_rust, used_keys
from .midi import INSTRUMENTS, MidiError
from .player import Player
from .theme import ACCENT, ALL, ANY_MADE, BG, DIM, FG, GENRES, KEYS, PANEL, SETLIST, UNKNOWN
from .widgets import Sidebar, SongList

FROZEN = getattr(sys, "frozen", False)  # running as the .exe
PACKAGE = Path(__file__).resolve().parent
HOME = Path(sys.executable).resolve().parent if FROZEN else PACKAGE.parent  # songs and settings live here
EXAMPLES = (Path(sys._MEIPASS) if FROZEN else HOME) / "examples"
EXE, LAUNCHER = "Rust Jukebox.exe", "Rust Jukebox.pyw"


def app_files():
    """[(file, name in the package)] a friend needs to run the app."""
    exe = Path(sys.executable) if FROZEN else HOME / EXE
    if exe.is_file():
        return [(exe, EXE)]
    return [(HOME / LAUNCHER, LAUNCHER)] + [(f, f"{PACKAGE.name}/{f.name}") for f in sorted(PACKAGE.glob("*.py"))]


class App:
    def __init__(self, root, library):
        self.root, self.lib, self.player = root, library, Player()
        self.songs, self.results, self.job, self.snapshot = [], queue.Queue(), 0, None
        self.band = None
        self.next_bind = 0  # position of “Copy bind 1 of 8”
        self.genre = library.config.get("genre") or (SETLIST if library.setlist else "New Year")
        self.instrument = tk.StringVar(value=library.config.get("instrument", "Wheelbarrow Piano"))
        if self.instrument.get() not in INSTRUMENTS:
            self.instrument.set("Wheelbarrow Piano")
        self.made_for, self.search = tk.StringVar(value=ANY_MADE), tk.StringVar()
        self.key, self.command, self.status = tk.StringVar(), tk.StringVar(), tk.StringVar()
        self.build()
        self.reload()
        self.ready_message()
        self.timer = root.after(200, self.poll)
        root.bind("<FocusIn>", lambda e: e.widget is root and self.reload_if_changed())
        root.protocol("WM_DELETE_WINDOW", self.close)

    # ---- layout
    def build(self):
        r = self.root
        scale = r.winfo_fpixels("1i") / 96
        px = lambda v: round(v * scale)
        r.title("Rust Jukebox")
        r.geometry(f"{px(1200)}x{min(px(860), r.winfo_screenheight() - px(90))}")
        r.minsize(px(900), px(480))
        r.configure(bg=BG)
        s = ttk.Style(r)
        s.theme_use("clam")
        s.configure(".", background=BG, foreground=FG, fieldbackground=PANEL, bordercolor="#45413c",
                    lightcolor=PANEL, darkcolor=PANEL, font=("Segoe UI", 10), arrowcolor=FG)
        s.configure("TButton", background="#3a3733", padding=(12, 6), borderwidth=0)
        s.map("TButton", background=[("disabled", PANEL), ("active", "#4b4742")], foreground=[("disabled", "#6d665e")])
        s.configure("Go.TButton", background=ACCENT, foreground="#ffffff", font=("Segoe UI Semibold", 11))
        s.map("Go.TButton", background=[("disabled", PANEL), ("active", "#e0523b")])
        s.map("TCombobox", fieldbackground=[("readonly", PANEL)], foreground=[("readonly", FG)],
              selectbackground=[("readonly", PANEL)], selectforeground=[("readonly", FG)])
        s.configure("Vertical.TScrollbar", background="#5d5750", troughcolor=PANEL, borderwidth=0)
        s.map("Vertical.TScrollbar", background=[("disabled", PANEL), ("active", "#77706a")])
        s.configure("Dim.TLabel", foreground=DIM)
        for option, value in (("background", PANEL), ("foreground", FG), ("selectBackground", ACCENT)):
            r.option_add(f"*TCombobox*Listbox.{option}", value)

        top = ttk.Frame(r, padding=(14, 12, 14, 10))
        top.pack(fill="x")
        ttk.Label(top, text="I play").pack(side="left")
        box = ttk.Combobox(top, textvariable=self.instrument, values=list(INSTRUMENTS), state="readonly", width=18)
        box.pack(side="left", padx=(6, 14))
        box.bind("<<ComboboxSelected>>", lambda e: self.change_instrument())
        ttk.Label(top, text="Songs made for").pack(side="left")
        self.made_box = ttk.Combobox(top, textvariable=self.made_for, state="readonly", width=18)
        self.made_box.pack(side="left", padx=(6, 14))
        self.made_box.bind("<<ComboboxSelected>>", lambda e: self.change_made_for())
        ttk.Label(top, text="Search").pack(side="left", padx=(0, 6))
        ttk.Button(top, text="Open folder", command=self.open_folder).pack(side="right")
        ttk.Button(top, text="Add MIDI files…", command=self.add_files).pack(side="right", padx=(14, 6))
        ttk.Entry(top, textvariable=self.search).pack(side="left", fill="x", expand=True)
        self.search.trace_add("write", lambda *a: self.fill())

        # The bottom is packed before the list so it stays visible in a small window.
        ttk.Label(r, textvariable=self.status, style="Dim.TLabel", padding=(14, 6, 14, 10)).pack(side="bottom", fill="x")
        low = ttk.Frame(r, padding=(14, 10, 14, 0))
        low.pack(side="bottom", fill="x")
        self.key_box = ttk.Combobox(low, textvariable=self.key, width=8)
        ttk.Label(low, text="Bind key").pack(side="left", padx=(0, 6))
        self.key_box.pack(side="left", padx=(0, 14))
        self.key.trace_add("write", lambda *a: self.list.draw())
        self.copy_button = ttk.Button(low, text="Copy command", style="Go.TButton",
                                      command=lambda: self.copy_play(self.list.selected))
        self.copy_button.pack(side="right", padx=(8, 0))
        self.play_button = ttk.Button(low, text="▶ Preview", width=11, command=self.play_or_pause)
        self.play_button.pack(side="right", padx=(8, 0))
        ttk.Entry(low, textvariable=self.command, state="readonly", font=("Consolas", 12)).pack(
            side="left", fill="x", expand=True, ipady=5)

        mid = ttk.Frame(r, padding=(14, 0))
        mid.pack(fill="both", expand=True)
        self.side = Sidebar(mid, self, scale)
        self.side.pack(side="left", fill="y", padx=(0, 10))
        right = ttk.Frame(mid)
        right.pack(side="left", fill="both", expand=True)
        self.tools = ttk.Frame(right, padding=(0, 0, 0, 8))
        ttk.Button(self.tools, text="▲", width=3, command=lambda: self.move_song(-1)).pack(side="left")
        ttk.Button(self.tools, text="▼", width=3, command=lambda: self.move_song(1)).pack(side="left", padx=(4, 12))
        ttk.Button(self.tools, text="Give every song its own key", command=self.give_keys).pack(side="left")
        self.next_button = ttk.Button(self.tools, command=self.copy_next)
        self.next_button.pack(side="left", padx=6)
        ttk.Button(self.tools, text="Share setlist with friends…", style="Go.TButton",
                   command=lambda: self.share(self.setlist_songs(), self.root)).pack(side="right")
        self.list = SongList(right, self, scale)
        self.list.bar.pack(side="right", fill="y")
        self.list.pack(side="left", fill="both", expand=True)

    def look(self, genre):
        """(icon, colour) of a category; library/looks.json can add or change them."""
        own = self.lib.looks.get(genre)
        return (own["icon"], own["color"]) if own else GENRES.get(genre, UNKNOWN)

    def is_big(self, genre):
        """Big collections stay out of “All songs” so they do not bury everything else."""
        return self.lib.looks.get(genre, {}).get("big", False)

    # ---- songs
    def reload_if_changed(self):
        if self.snapshot != self.lib.folders():
            self.reload()

    def reload(self):
        chosen = self.list.selected and self.list.selected.key
        playing = self.player.song and self.player.song.key
        self.snapshot = self.lib.folders()
        self.songs = self.lib.songs()
        by_key = {s.key: s for s in self.songs}
        self.list.selected = by_key.get(chosen)
        self.player.song = by_key.get(playing, self.player.song)
        counts = Counter(s.genre for s in self.songs)
        counts[ALL] = sum(n for g, n in counts.items() if not self.is_big(g))
        self.entries = {e[0]: e for e in self.lib.setlist}
        counts[SETLIST] = sum(k in by_key for k in self.entries)
        if not counts.get(self.genre) and self.genre != SETLIST:
            self.genre = ALL
        self.counts = counts
        self.side.set_counts(counts)
        made = {s.made_for for s in self.songs}
        self.made_box["values"] = [ANY_MADE] + [i for i in INSTRUMENTS if i in made]
        taken = used_keys(self.lib.rust)
        free = [k for k in KEYS if k not in taken]
        self.key_box["values"] = free
        if not self.key.get() and free:
            self.key.set(free[0])
        self.fill()
        self.job += 1
        unknown = [s for s in self.songs if s.melody is None]
        threading.Thread(target=self.measure, args=(self.job, unknown), daemon=True).start()

    def measure(self, job, songs):
        """Background: read length and parts of songs seen for the first time."""
        for song in songs:
            if job != self.job:
                return
            try:
                self.lib.measure(song)
            except (OSError, MidiError):
                song.seconds, song.melody, song.drums = 0, 0, 0
        self.results.put(job)

    def fill(self):
        words, made = self.search.get().lower().split(), self.made_for.get()
        rows, songs = [], self.songs
        if self.genre == SETLIST:
            songs = self.setlist_songs()
            self.tools.pack(side="top", fill="x", before=self.list.bar)
        else:
            self.tools.pack_forget()
        for s in songs:
            if self.genre != SETLIST and (self.is_big(s.genre) if self.genre == ALL else s.genre != self.genre):
                continue
            if made != ANY_MADE and s.made_for != made:
                continue
            title = s.title.lower()
            if all(w in title for w in words):
                rows.append(s)
        self.list.set_rows(rows)
        self.show_command()
        self.show_next()

    def set_genre(self, genre):
        self.genre = genre
        self.lib.config["genre"] = genre
        self.side.draw()
        self.list.selected = None
        self.fill()

    def poll(self):
        self.timer = self.root.after(200, self.poll)
        while not self.results.empty():
            if self.results.get() == self.job:
                self.list.draw()
                self.show_command()
                self.show_next()
                self.lib.save_index()
        if self.player.check_finished():
            self.player_changed()

    def show_command(self):
        song = self.list.selected
        usable = bool(song) and song.plays_on(self.instrument.get())
        self.command.set(f"instruments.playrecording {self.lib.file_name(song, self.instrument.get())}" if usable else "")
        self.copy_button.state(["!disabled" if usable else "disabled"])

    def ready_message(self):
        if self.lib.rust:
            self.status.set("Double-click a song to preview it, click to pause. "
                            "In Rust: hold the instrument, press F1, paste, Enter.")
        else:
            self.status.set("Rust was not found. Copy any command to choose its folder.")

    # ---- setlist
    def entry(self, song):
        """The song's [key, bind] setlist entry, or None."""
        return self.entries.get(song.key)

    def setlist_songs(self):
        by_key = {s.key: s for s in self.songs}
        return [by_key[k] for k, _ in self.lib.setlist if k in by_key]

    def key_for(self, song):
        """The song's own key from the setlist, otherwise the chosen bind key."""
        entry = self.entry(song)
        return (entry and entry[1]) or self.key.get().strip().lower()

    def setlist_changed(self):
        self.lib.save_setlist()
        self.entries = {e[0]: e for e in self.lib.setlist}
        self.counts[SETLIST] = len(self.setlist_songs())
        self.side.set_counts(self.counts)
        self.next_bind = 0
        if self.genre == SETLIST:
            self.fill()
        else:
            self.list.draw()

    def toggle_star(self, song):
        entry = self.entry(song)
        if entry:
            self.lib.setlist.remove(entry)
        else:
            self.lib.setlist.append([song.key, ""])
        self.setlist_changed()

    def move_song(self, step):
        song = self.list.selected
        shown = self.list.rows
        if song not in shown or not 0 <= shown.index(song) + step < len(shown):
            return
        # Swap with the neighbour on screen, which may not be adjacent in the file.
        other = self.entry(shown[shown.index(song) + step])
        a, b = self.lib.setlist.index(self.entry(song)), self.lib.setlist.index(other)
        self.lib.setlist[a], self.lib.setlist[b] = self.lib.setlist[b], self.lib.setlist[a]
        self.setlist_changed()

    def give_keys(self):
        taken = set(used_keys(self.lib.rust)) | {e[1] for e in self.lib.setlist}
        free = [k for k in KEYS if k not in taken]
        for e in self.lib.setlist:
            if not e[1] and free:
                e[1] = free.pop(0)
        self.setlist_changed()
        without = sum(not e[1] for e in self.lib.setlist)
        self.status.set(f"There were not enough free keys: {without} songs have none." if without else
                        "Every song has its own key. Now copy the binds one by one and paste each in Rust.")

    def bindable(self):
        return [s for s in self.setlist_songs() if self.entry(s)[1] and s.plays_on(self.instrument.get())]

    def show_next(self):
        total = len(self.bindable())
        self.next_button["text"] = f"Copy bind {min(self.next_bind + 1, total)} of {total}" if total else "Copy binds"
        self.next_button.state(["!disabled" if total else "disabled"])

    def copy_next(self):
        songs = self.bindable()
        if not songs:
            return
        i = self.next_bind % len(songs)
        self.list.select(songs[i]) if songs[i] in self.list.rows else None
        if self.copy_bind(songs[i]):
            self.next_bind = (i + 1) % len(songs)
            self.show_next()

    def open_band(self, song):
        """One band window at a time; opening another song replaces it."""
        if self.band and self.band.winfo_exists():
            if self.band.song.key == song.key:
                self.band.lift()
                self.band.focus_set()
                return
            self.band.close()
        self.band = BandWindow(self, song)

    def share(self, songs, parent):
        if not songs:
            self.status.set("Put some songs in the setlist first: click the ☆ next to them.")
            return
        target = filedialog.asksaveasfilename(parent=parent, title="Save package for friends", defaultextension=".zip",
                                              initialfile="Rust Jukebox.zip", filetypes=[("Zip file", "*.zip")])
        if target:
            self.write_share(songs, Path(target), parent)

    def write_share(self, songs, target, parent):
        try:
            self.lib.share(songs, target, app_files())
        except (OSError, MidiError) as e:
            messagebox.showerror("Rust Jukebox", f"Could not make the package:\n{e}", parent=parent)
            return
        size = target.stat().st_size / 1e6
        messagebox.showinfo("Rust Jukebox", f"Saved {target.name} ({size:.0f} MB) with {len(songs)} "
                            f"song{'s' * (len(songs) != 1)}.\n\nSend it to your friends. How to start is in READ ME.txt.",
                            parent=parent)

    # ---- preview
    def single_click(self, song):
        """Pause whatever is playing; a click on the paused song continues it."""
        if self.player.state == "playing" or (self.player.state == "paused" and self.player.song is song):
            self.toggle()

    def toggle(self):
        self.player.toggle()
        self.player_changed()

    def play_or_pause(self):
        song = self.list.selected
        if self.player.state == "playing" or (self.player.state == "paused" and self.player.song is song):
            self.toggle()
        elif song:
            self.preview(song)

    def player_changed(self):
        state, song = self.player.state, self.player.song
        self.play_button["text"] = {"playing": "⏸ Pause", "paused": "▶ Continue"}.get(state, "▶ Preview")
        if song:
            self.status.set(f"{state.capitalize()}: {song.title} on {self.instrument.get()} (approximate sound)")
        else:
            self.ready_message()
        self.list.draw()

    def preview(self, song):
        try:
            data = self.lib.render(song, self.instrument.get())
        except (OSError, MidiError) as e:
            self.status.set(f"Cannot preview: {e}")
            return
        played = data is not None and self.player.play(data, song)
        if data is None:
            self.player.stop()
        self.player_changed()
        if data is None:
            self.status.set("This song has no part for this instrument.")
        elif not played:
            self.status.set("Windows could not play the preview. The song can still work in Rust.")

    # ---- actions
    def change_instrument(self):
        self.player.stop()
        self.player_changed()
        self.lib.config["instrument"] = self.instrument.get()
        self.lib.save()
        self.next_bind = 0
        self.show_command()
        self.show_next()

    def change_made_for(self):
        if self.made_for.get() != ANY_MADE:
            self.instrument.set(self.made_for.get())
            self.change_instrument()
        self.fill()

    def copy(self, song, template, done):
        """Put the song in Rust's folder, then copy the command."""
        if not song or not song.plays_on(self.instrument.get()):
            return False
        text = self.copy_text(lambda: self.lib.install(song, self.instrument.get()),
                              template.format(self.lib.file_name(song, self.instrument.get())))
        self.status.set(f"{text}   {done}" if text else "The song was not copied.")
        return bool(text)

    def copy_text(self, install, text):
        """Run install(), then copy the text. Returns the message to show, or "" if nothing was copied."""
        if not self.lib.rust and not self.choose_rust():
            return ""
        try:
            if not install():
                return ""
        except (OSError, MidiError) as e:
            messagebox.showerror("Rust Jukebox", f"Could not put the song in Rust's folder:\n\n{e}")
            return ""
        self.root.clipboard_clear()
        self.root.clipboard_append(text)
        return f"Copied: {text}"

    def copy_play(self, song):
        self.copy(song, "instruments.playrecording {}", "Press F1 in Rust, paste, Enter.")

    def copy_autoplay(self, song):
        self.copy(song, "instruments.overrideautoplay {}", "Undo with instruments.clearautoplayoverride")

    def copy_bind(self, song):
        key = self.key_for(song)
        return self.key_ok(key) and self.copy(song, f"bind {key} instruments.playrecording {{}}", f"After pasting it once, press {key.upper()} to play.")

    def key_ok(self, key):
        if not re.fullmatch(r"[a-z0-9]+|\[[a-z0-9]+(\+[a-z0-9]+)+\]", key):
            self.status.set("Choose a bind key first, for example k, f5 or [leftctrl+k].")
            return False
        current = used_keys(self.lib.rust).get(key)
        return not current or messagebox.askyesno(
            "Key already used", f"In Rust, “{key}” already does:\n{current}\n\nCopy a bind that replaces it?")

    def choose_rust(self):
        folder = filedialog.askdirectory(title="Choose the Rust game folder (the one with RustClient.exe)")
        if not folder:
            return False
        if not is_rust(folder):
            messagebox.showerror("Rust Jukebox", "RustClient.exe is not in that folder.")
            return False
        self.lib.config["rust"] = folder
        self.lib.save()
        return True

    def add_files(self):
        self.add(filedialog.askopenfilenames(title="Add MIDI files", filetypes=[("MIDI files", "*.mid *.midi")]))

    def add(self, files):
        added, failed = [], []
        for f in files:
            try:
                added.append(self.lib.add(f))
            except (OSError, MidiError) as e:
                failed.append(f"{Path(f).name}: {e}")
        if added:
            self.search.set("")
            self.made_for.set(ANY_MADE)
            self.genre = MY_SONGS
            self.reload()
            self.list.select(next(s for s in self.songs if s.path == added[-1]))
        if failed:
            messagebox.showwarning("Rust Jukebox", "Not added:\n" + "\n".join(failed))

    def open_folder(self):
        os.startfile(self.lib.folder / MY_SONGS)

    def close(self):
        self.job += 1
        self.root.after_cancel(self.timer)
        try:
            self.player.close()
            self.lib.save()
            self.lib.save_index()
        finally:
            self.root.destroy()  # close even if the disk is full or read-only


def show_error(kind, error, trace):
    """Unexpected errors would be invisible without a console, so show them."""
    details = "".join(traceback.format_exception(kind, error, trace)[-3:])
    messagebox.showerror("Rust Jukebox", f"Something went wrong:\n\n{details}")


def main():
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except (AttributeError, OSError):
        pass
    root = tk.Tk()
    root.report_callback_exception = show_error
    try:
        App(root, Library(HOME / "library", HOME / "config.json", EXAMPLES))
    except OSError as e:
        messagebox.showerror("Rust Jukebox", "Cannot write next to the app. Unpack the whole folder to a normal place, "
                             f"such as Documents, and start it from there.\n\n{e}")
        return
    root.mainloop()
