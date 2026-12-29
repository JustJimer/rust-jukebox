"""Song library, Rust folder detection and installing songs into the game."""
import json
import os
import re
import shutil
import zipfile
from pathlib import Path

from . import band
from .midi import DRUM_CHANNEL, INSTRUMENTS, MARK, arrange, command_name, read_notes, write_midi

MY_SONGS = "My songs"
LOOKS_FILE = "looks.json"
DRUM_KIT = "Junkyard Drum Kit"
ENGINE = 2  # raise when arranging changes, so installed files are rebuilt


def find_rust():
    """Return the Rust game folder from Steam's own records, or None."""
    steams = []
    try:
        import winreg
        for root, key, value in ((winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam", "SteamPath"),
                                 (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam", "InstallPath")):
            try:
                with winreg.OpenKey(root, key) as k:
                    steams.append(Path(winreg.QueryValueEx(k, value)[0]))
            except OSError:
                pass
    except ImportError:
        pass
    for steam in steams:
        folders = [steam]
        try:
            text = (steam / "steamapps/libraryfolders.vdf").read_text("utf8", "replace")
            folders += [Path(p.replace("\\\\", "\\")) for p in re.findall(r'"path"\s+"([^"]+)"', text)]
        except OSError:
            pass
        for folder in folders:
            if is_rust(folder / "steamapps/common/Rust"):
                return folder / "steamapps/common/Rust"
    return None


def is_rust(folder):
    return (Path(folder) / "RustClient.exe").is_file()


def used_keys(rust):
    """Map key -> what it currently does, from Rust's keys.cfg. Song binds do not count as used."""
    try:
        text = (Path(rust) / "cfg/keys.cfg").read_text("utf8", "replace")
    except (OSError, TypeError):
        return {}
    return {m[1].lower(): m[2].strip() for m in re.finditer(r"^bind (\S+) (.+)$", text, re.M)
            if "instruments.playrecording" not in m[2]}


README = """RUST JUKEBOX

1. Unpack this whole folder somewhere (do not run it from inside the zip).
2. Start "Rust Jukebox". Windows may warn about an unknown app, because it is home-made
   and not signed. Only run it if you trust the friend who sent it.
3. Double-click a song to hear it. Click "Copy", then in Rust hold the instrument,
   press F1, paste, Enter.

PLAYING AS A BAND
Click "Band" on a song, find your line, and use "Copy bind". That click also puts your
part in Rust's folder, so do it even if a friend already sent you the command.
Paste it once in Rust.
Then everybody presses their key at the same moment: 3, 2, 1, go!

WITHOUT THE APP
If there is a "Without the app" folder: copy the "instruments" folder from it into your
Rust folder (Steam > Rust > Manage > Browse local files). Your command is in commands.txt.
"""


class Song:
    """One MIDI file: library/<genre>/[<instrument it was made for>/]<title>.mid"""
    __slots__ = ("key", "path", "genre", "made_for", "title", "name", "seconds", "melody", "drums")

    def plays_on(self, instrument):
        """False if the song has no part for the instrument; unknown songs count as playable."""
        if self.melody is None:
            return True
        return bool(self.drums if INSTRUMENTS[instrument].lead == "drums" else self.melody)


class Library:
    def __init__(self, folder, config_file, examples=None):
        self.folder, self.config_file = Path(folder), Path(config_file)
        if examples and not self.folder.exists() and Path(examples).is_dir():
            shutil.copytree(examples, self.folder)  # first start: something to play right away
        self.index_file = self.config_file.with_name("index.json")
        self.config = self._read(self.config_file)
        # key -> [file size, command name, seconds, melody notes, drum notes]. Names are remembered
        # here so that adding songs never changes a command you have already bound to a key.
        self.index = self._read(self.index_file)
        # The same folder can be spelled differently (d:/steam, D:\\Steam), so compare normalised paths.
        self.config["installed"] = {os.path.normcase(k): v for k, v in self.config.get("installed", {}).items()}
        # Optional: {"Folder name": {"icon": "🎁", "color": "#4fd07a", "big": true}}
        self.looks = {k: {"icon": "♪", "color": "#b5aca1", **v}
                      for k, v in self._read(self.folder / LOOKS_FILE).items() if isinstance(v, dict)}
        self._last = (None, None)
        self._parts = (None, None)
        # Shared with friends: {"songs": [[song key, bind key or ""]], "bands": {song key: [[player, instrument, role]]}}
        self.setlist_file = self.config_file.with_name("setlist.json")
        saved = self._read(self.setlist_file)
        self.setlist = [[str(e[0]), str(e[1])] for e in saved.get("songs", []) if len(e) == 2]
        self.bands = {k: v for k, v in saved.get("bands", {}).items()
                      if v and all(len(p) == 3 and p[1] in INSTRUMENTS and p[2] in band.ROLES for p in v)}
        (self.folder / MY_SONGS).mkdir(parents=True, exist_ok=True)

    @staticmethod
    def _read(file):
        try:
            data = json.loads(file.read_text("utf8"))
        except (OSError, ValueError):
            return {}
        return data if isinstance(data, dict) else {}

    @staticmethod
    def _write(file, data):
        temp = file.with_suffix(".tmp")
        temp.write_text(json.dumps(data, ensure_ascii=False, indent=0), "utf8")
        temp.replace(file)

    def save(self):
        self._write(self.config_file, self.config)

    def save_index(self):
        self._write(self.index_file, self.index)

    def save_setlist(self):
        self._write(self.setlist_file, {"songs": self.setlist, "bands": self.bands})

    @property
    def rust(self):
        saved = self.config.get("rust")
        if saved and is_rust(saved):
            return Path(saved)
        return find_rust()

    def folders(self):
        """{folder: modification time}; changes whenever a file is added or removed."""
        out = {}
        for genre in (e for e in os.scandir(self.folder) if e.is_dir()):
            out[genre.path] = genre.stat().st_mtime_ns
            for e in os.scandir(genre.path):
                if e.is_dir():
                    out[e.path] = e.stat().st_mtime_ns
        return out

    def songs(self):
        found = []
        for folder in self.folders():
            for e in os.scandir(folder):
                if e.name.lower().endswith((".mid", ".midi")) and e.is_file():
                    song = Song()
                    song.path = Path(e.path)
                    parts = song.path.relative_to(self.folder).parts
                    song.key, song.genre, song.title = "/".join(parts), parts[0], song.path.stem
                    song.made_for = parts[1] if len(parts) > 2 and parts[1] in INSTRUMENTS else ""
                    found.append((song, e.stat().st_size))
        self._follow_moves(found)
        # New songs get names in this order: the bundled ones first, your own last.
        found.sort(key=lambda f: (f[0].genre == MY_SONGS, bool(f[0].made_for), f[0].key.lower()))
        taken = {v[1] for v in self.index.values()}
        for song, size in found:
            entry = self.index.get(song.key)
            if not entry:
                base = name = command_name(song.title)
                n = 2
                while name in taken:
                    name, n = f"{base}_{n}", n + 1
                taken.add(name)
                entry = self.index[song.key] = [size, name, None, None, None]
            elif entry[0] != size:
                entry[0], entry[2:] = size, [None, None, None]
            song.name, song.seconds, song.melody, song.drums = entry[1:]
        return sorted((s for s, _ in found), key=lambda s: s.title.lower())

    def _follow_moves(self, found):
        """A file moved to another folder keeps its command, setlist place and band."""
        here = {song.key for song, _ in found}
        lost = {}
        for key, entry in self.index.items():
            if key not in here:
                lost.setdefault((Path(key).name, entry[0]), []).append(key)
        if not lost:
            return
        for song, size in found:
            old = lost.get((song.path.name, size), [])
            if song.key in self.index or len(old) != 1:
                continue  # known already, or not clear which file it was
            old = old.pop()
            self.index[song.key] = self.index.pop(old)
            self.index[song.key][2:] = [None, None, None]  # the folder decides what counts as drums
            for e in self.setlist:
                if e[0] == old:
                    e[0] = song.key
            if old in self.bands:
                self.bands[song.key] = self.bands.pop(old)
            self.save_setlist()

    def measure(self, song):
        """Fill in length and available parts by reading the file."""
        notes = read_notes(song.path.read_bytes())
        drums = len(notes) if song.made_for == DRUM_KIT else sum(n.channel == DRUM_CHANNEL for n in notes)
        song.seconds = round(max(n.end for n in notes))
        song.melody, song.drums = len(notes) - drums, drums
        self.index[song.key][2:] = [song.seconds, song.melody, song.drums]

    def add(self, source):
        """Copy a MIDI file into 'My songs'. Raises MidiError if it is not playable."""
        source = Path(source)
        read_notes(source.read_bytes())
        target, n = self.folder / MY_SONGS / f"{source.stem}.mid", 2
        while target.exists():
            target, n = target.with_name(f"{source.stem} {n}.mid"), n + 1
        shutil.copyfile(source, target)
        return target

    def notes(self, song):
        if self._last[0] != song.path:
            self._last = (song.path, read_notes(song.path.read_bytes()))
        return self._last[1]

    def render(self, song, instrument):
        """MIDI bytes of the song arranged for the instrument, or None if it has no part for it."""
        spec = INSTRUMENTS[instrument]
        made_for_drums = song.made_for == DRUM_KIT
        if made_for_drums and spec.lead != "drums":
            return None
        notes = arrange(self.notes(song), spec, made_for_drums)
        return write_midi(notes, spec.program, spec.lead == "drums") if notes else None

    def file_name(self, song, instrument):
        suffix = INSTRUMENTS[instrument].suffix
        return f"{song.name}_{suffix}" if suffix else song.name

    # ---- band
    def parts(self, song, lineup):
        """[(role, notes)] for a lineup of [player, instrument, role]."""
        players = [(instrument, role) for _, instrument, role in lineup]
        wanted = (song.path, players)
        if self._parts[0] != wanted:
            self._parts = (wanted, band.split(self.notes(song), players, song.made_for == DRUM_KIT))
        return self._parts[1]

    def band_preview(self, song, lineup):
        parts = self.parts(song, lineup)
        return band.together(parts, [p[1:] for p in lineup]) if any(notes for _, notes in parts) else None

    def part_name(self, song, lineup, i):
        return f"{song.name}_band{i + 1}_{INSTRUMENTS[lineup[i][1]].suffix or 'piano'}"

    def render_part(self, song, lineup, i):
        spec, notes = INSTRUMENTS[lineup[i][1]], self.parts(song, lineup)[i][1]
        if notes and notes[0].start > 0.05:
            # A barely audible note at zero, so a part that enters late still counts from the common start.
            notes = [notes[0]._replace(start=0.0, end=0.03, vel=1)] + notes
        return write_midi(notes, spec.program, spec.lead == "drums") if notes else None

    def install_part(self, song, lineup, i):
        return self._put(song, self.part_name(song, lineup, i), [p[1:] for p in lineup],
                         lambda: self.render_part(song, lineup, i))

    # ---- sharing
    def share(self, songs, target, app_files):
        """Write a zip a friend can unpack and run: the app, only these songs, and ready-made band parts.

        app_files: [(file, name in the package)]"""
        keys = {s.key for s in songs}
        index = {s.key: self.index[s.key] for s in songs}
        setlist = [e for e in self.setlist if e[0] in keys]
        setlist += [[s.key, ""] for s in songs if s.key not in {e[0] for e in setlist}]
        bands = {k: v for k, v in self.bands.items() if k in keys}
        lines, temp = [], Path(target).with_suffix(".part")
        top = "Rust Jukebox/"
        try:
            with zipfile.ZipFile(temp, "w", zipfile.ZIP_DEFLATED) as z:
                for f, name in app_files:
                    z.write(f, top + name)
                looks = {s.genre: self.looks[s.genre] for s in songs if s.genre in self.looks}
                if looks:
                    z.writestr(f"{top}library/{LOOKS_FILE}", json.dumps(looks, ensure_ascii=False))
                for s in songs:
                    z.write(s.path, f"{top}library/{s.key}")
                    for i, (player, instrument, _) in enumerate(bands.get(s.key, ())):
                        data = self.render_part(s, bands[s.key], i)
                        if data:
                            name = self.part_name(s, bands[s.key], i)
                            z.writestr(f"{top}Without the app/instruments/{name}.mid", data)
                            lines.append(f"{s.title} | {player} | {instrument}\n    instruments.playrecording {name}")
                z.writestr(top + "index.json", json.dumps(index, ensure_ascii=False))
                z.writestr(top + "setlist.json", json.dumps({"songs": setlist, "bands": bands}, ensure_ascii=False))
                z.writestr(top + "READ ME.txt", README.replace("\n", "\r\n"))
                if lines:
                    z.writestr(top + "Without the app/commands.txt", "\r\n\r\n".join(lines).replace("\n    ", "\r\n    "))
            os.replace(temp, target)
        finally:
            temp.unlink(missing_ok=True)

    # ---- putting files in the game
    def install(self, song, instrument):
        """Put the arranged song in Rust's instruments folder. Returns False if there is no part."""
        return self._put(song, self.file_name(song, instrument), None, lambda: self.render(song, instrument))

    def _put(self, song, name, lineup, render):
        rust = self.rust
        if not rust:
            raise OSError("Rust folder not found")
        target = rust / "instruments" / (name + ".mid")
        stat = song.path.stat()
        stamp = [ENGINE, str(song.path), stat.st_mtime_ns, stat.st_size]
        if lineup:
            stamp.append([list(p) for p in lineup])
        mine, place = self.config["installed"], os.path.normcase(target)
        if target.exists():
            if mine.get(place) == stamp:
                return True
            if place not in mine and MARK not in target.read_bytes():
                raise OSError(f"{target} is already there and was not made by this app, so it was left alone. "
                              "Move or rename it, then try again.")
        data = render()
        if data is None:
            return False
        target.parent.mkdir(exist_ok=True)
        target.write_bytes(data)
        mine[place] = stamp
        self.save()
        return True
