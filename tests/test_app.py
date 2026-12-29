"""Run: python tests/test_app.py   (uses temporary folders, never the real game)"""
import json
import sys
import tempfile
import time
import tkinter as tk
import types
import unittest
import zipfile
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from rust_jukebox import app as app_module
from rust_jukebox import band
from rust_jukebox.library import Library
from rust_jukebox.midi import *

EXAMPLES = ROOT / "examples"


def smf(*tracks, division=480):
    out = b"MThd" + bytes((0, 0, 0, 6, 0, 1, 0, len(tracks))) + division.to_bytes(2, "big")
    return out + b"".join(b"MTrk" + len(t).to_bytes(4, "big") + t for t in tracks)


class Core(unittest.TestCase):
    def test_tempo_in_other_track_and_running_status(self):
        tempo = b"\x00\xff\x51\x03\x0f\x42\x40\x00\xff\x2f\x00"  # 1 s per beat
        notes = b"\x00\x90\x3c\x40\x83\x60\x3c\x00\x00\x40\x40\x83\x60\x40\x00\x00\xff\x2f\x00"
        got = read_notes(smf(tempo, notes))
        self.assertEqual([(n.pitch, round(n.start, 3), round(n.end, 3)) for n in got], [(60, 0, 1), (64, 1, 2)])

    def test_bad_files(self):
        for data in (b"", b"hello", b"MThd", smf(b"\x00\xff\x2f\x00")):
            with self.assertRaises(MidiError):
                read_notes(data)

    def test_all_songs_fit_all_instruments(self):
        files = list(EXAMPLES.glob("*/*.mid"))
        self.assertEqual(len(files), 6)
        own = sorted((ROOT / "library").glob("**/*.mid"))  # plus a sample of your own library, if you have one
        for f in files + own[::max(1, len(own) // 120)]:
            try:
                read_notes(f.read_bytes())
            except MidiError:
                continue
            notes = read_notes(f.read_bytes())
            for name, spec in INSTRUMENTS.items():
                got = arrange(notes, spec)
                if not any(n.channel != 9 for n in notes):
                    continue
                if spec.lead == "drums":
                    continue
                with self.subTest(song=f.stem, instrument=name):
                    self.assertTrue(got)
                    self.assertLess(got[0].start, 0.001)
                    self.assertTrue(all(spec.low <= n.pitch <= spec.high for n in got))
                    self.assertTrue(all(n.channel != 9 for n in got))
                    edges = sorted([(n.start, 1) for n in got] + [(n.end, -1) for n in got])
                    now = 0
                    for _, d in edges:
                        now += d
                        self.assertLessEqual(now, spec.voices)
                    self.assertEqual(len(read_notes(write_midi(got))), len(got))

    def test_names(self):
        self.assertEqual(command_name("Jingle Bells (Epic)!"), "jingle_bells_epic")
        self.assertEqual(command_name("Катюша"), "katyusha")
        self.assertEqual(command_name("???"), "song")
        self.assertEqual(command_name("Con"), "con_song")  # con.mid cannot exist on Windows

    def test_damaged_data_bytes_stay_valid(self):
        got = read_notes(smf(b"\x00\x90\xbc\x40\x83\x60\x80\xbc\x00\x00\xff\x2f\x00"))
        self.assertTrue(all(0 <= n.pitch <= 127 for n in got))
        read_notes(write_midi(got))


class Band(unittest.TestCase):
    def load(self, key):
        return read_notes((EXAMPLES / f"{key}.mid").read_bytes())

    def test_parts(self):
        players = [(i, "Auto") for i in ("Wheelbarrow Piano", "Plumber's Trumpet", "Sousaphone", "Junkyard Drum Kit")]
        for key in [f.relative_to(EXAMPLES).with_suffix("").as_posix() for f in EXAMPLES.glob("*/*.mid")]:
            with self.subTest(key):
                notes = self.load(key)
                parts = band.split(notes, players)
                self.assertEqual([r for r, _ in parts], ["Chords", "Melody", "Bass", "Drums"])
                self.assertEqual(bool(parts[3][1]), any(n.channel == 9 for n in notes))
                average = lambda p: sum(n.pitch for n in p) / len(p)
                self.assertGreater(average(parts[1][1]), average(parts[2][1]))
                for (instrument, _), (_, got) in zip(players[:3], parts):
                    spec = INSTRUMENTS[instrument]
                    self.assertTrue(got and all(spec.low <= n.pitch <= spec.high for n in got))

    def test_melody_is_the_tune_and_in_sync(self):
        notes = self.load("New Year/We Wish You a Merry Christmas")
        melody = band.split(notes, [("Pan Flute", "Auto"), ("Sousaphone", "Auto")])[0][1]
        self.assertEqual([n.pitch % 12 for n in melody[:9]], [2, 7, 7, 9, 7, 6, 4, 4, 4])  # D G G A G F# E E E
        first = min(n.start for n in notes)
        starts = {round(n.start - first, 3) for n in notes}
        self.assertTrue(all(round(n.start, 3) in starts for n in melody))

    def test_nobody_is_left_out(self):
        tune = [Note(i * 0.5, i * 0.5 + 0.4, 72 + i % 5, 90, 0) for i in range(20)]
        parts = band.split(tune, [("Pan Flute", "Auto"), ("Sousaphone", "Auto"), ("Acoustic Guitar", "Auto")])
        self.assertEqual([r for r, _ in parts], ["Melody", band.DOUBLE, band.DOUBLE])
        self.assertTrue(all(len(n) == 20 for _, n in parts))


class Gui(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.rust = base / "Rust"
        (self.rust / "cfg").mkdir(parents=True)
        (self.rust / "RustClient.exe").touch()
        (self.rust / "cfg/keys.cfg").write_text("bind k +taken\nbind f1 consoletoggle\n")
        kit = "Junkyard Drum Kit"
        for source, target in (("New Year/Silent Night", "New Year/Silent Night"), ("New Year/Jingle Bells", "Popular/Jingle Bells"),
                               ("Classical/Ode to Joy", f"Rock & Metal/{kit}/Beat"), ("New Year/Auld Lang Syne", "Pack/Tune")):
            target = base / "lib" / f"{target}.mid"
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes((EXAMPLES / f"{source}.mid").read_bytes())
        (base / "lib/looks.json").write_text('{"Pack": {"big": true}}')
        self.lib = Library(base / "lib", base / "config.json")
        self.lib.config.update(rust=str(self.rust), genre="All songs")
        self.mod = app_module
        self.root = tk.Tk()
        self.app = self.mod.App(self.root, self.lib)
        self.app.player._send = self.fake_mci
        self.sent, self.mode = [], "playing"
        self.wait()

    def fake_mci(self, command):
        self.sent.append(command.split()[0])
        return self.mode if command.startswith("status") else ""

    def tearDown(self):
        self.app.close()
        self.tmp.cleanup()

    def wait(self):
        end = time.time() + 20
        while any(s.melody is None for s in self.app.songs) and time.time() < end:
            self.root.update()
            time.sleep(0.02)
        self.root.update()

    def song(self, name):
        return next(s for s in self.app.songs if s.name == name)

    def press(self, name, x=300, double=False):
        """A real click sequence as Tk delivers it: a double click is a single click first."""
        rows = self.app.list
        y = (rows.rows.index(self.song(name)) - rows.top) * rows.row_height + 5
        event = types.SimpleNamespace(x=x, y=y)
        rows.click(event, False)
        if double:
            rows.click(event, True)

    def button(self, action):
        return next((l + r) // 2 for a, _, l, r in self.app.list.buttons() if a == action)

    def test_double_click_plays_and_single_click_pauses(self):
        player = self.app.player
        self.press("jingle_bells")
        self.assertEqual(player.state, "stopped")
        self.press("jingle_bells", double=True)
        self.assertEqual((player.state, player.song.name), ("playing", "jingle_bells"))
        self.press("jingle_bells")
        self.assertEqual(player.state, "paused")
        self.press("silent_night")
        self.assertEqual(player.state, "paused")
        self.press("jingle_bells")
        self.assertEqual(player.state, "playing")
        self.press("silent_night")
        self.assertEqual(player.state, "paused")
        self.press("silent_night", double=True)
        self.assertEqual((player.state, player.song.name), ("playing", "silent_night"))
        self.mode = "stopped"
        self.root.after_cancel(self.app.timer)
        self.app.poll()
        self.assertEqual(player.state, "stopped")

    def test_row_buttons(self):
        a, folder = self.app, self.rust / "instruments"
        self.assertFalse(folder.exists())  # nothing is installed until it is needed
        self.press("silent_night", self.button("copy"))
        self.assertEqual(self.root.clipboard_get(), "instruments.playrecording silent_night")
        self.assertEqual([p.name for p in folder.iterdir()], ["silent_night.mid"])
        self.assertNotIn("k", a.key_box["values"])
        a.key.set("o")
        self.press("jingle_bells", self.button("bind"))
        self.assertEqual(self.root.clipboard_get(), "bind o instruments.playrecording jingle_bells")
        self.press("silent_night", self.button("tune"))
        self.assertEqual(self.root.clipboard_get(), "instruments.overrideautoplay silent_night")
        a.key.set("k")
        with mock.patch.object(self.mod.messagebox, "askyesno", return_value=False) as ask:
            self.press("jingle_bells", self.button("bind"))
        ask.assert_called_once()
        self.assertTrue(self.root.clipboard_get().startswith("instruments.overrideautoplay"))
        self.assertEqual(a.player.state, "stopped")

    def test_filters_and_drum_files(self):
        a = self.app
        names = lambda: [s.name for s in a.list.rows]
        self.assertEqual(names(), ["beat", "jingle_bells", "silent_night"])  # Pack is a separate collection
        a.set_genre("Pack")
        self.assertEqual(names(), ["tune"])
        a.set_genre("All songs")
        self.assertFalse(self.song("beat").plays_on("Wheelbarrow Piano"))
        a.made_for.set("Junkyard Drum Kit")
        a.change_made_for()
        self.assertEqual((names(), a.instrument.get()), (["beat"], "Junkyard Drum Kit"))
        self.press("beat", self.button("copy"))
        self.assertEqual(self.root.clipboard_get(), "instruments.playrecording beat_drums")
        got = read_notes((self.rust / "instruments/beat_drums.mid").read_bytes())
        self.assertEqual({n.channel for n in got}, {9})

    def test_add_keeps_old_names(self):
        a, base = self.app, Path(self.tmp.name)
        good, bad = base / "Silent Night.mid", base / "bad.mid"
        good.write_bytes((EXAMPLES / "Classical/Ode to Joy.mid").read_bytes())
        bad.write_bytes(b"nope")
        with mock.patch.object(self.mod.messagebox, "showwarning") as warn:
            a.add([str(good), str(bad)])
        warn.assert_called_once()
        self.wait()
        self.assertEqual(a.command.get(), "instruments.playrecording silent_night_2")
        (self.lib.folder / "New Year/Silent Night.mid").unlink()
        a.reload_if_changed()
        self.assertEqual([s.name for s in a.songs if s.title == "Silent Night"], ["silent_night_2"])

    def test_setlist(self):
        a = self.app
        for name in ("jingle_bells", "silent_night"):
            self.press(name, 10)
        a.set_genre("Setlist")
        names = lambda: [s.name for s in a.list.rows]
        self.assertEqual(names(), ["jingle_bells", "silent_night"])
        a.list.select(self.song("silent_night"))
        a.move_song(-1)
        self.assertEqual(names(), ["silent_night", "jingle_bells"])
        a.give_keys()
        copied = []
        for _ in range(2):
            a.copy_next()
            copied.append(self.root.clipboard_get())
        self.assertEqual(copied, ["bind o instruments.playrecording silent_night", "bind i instruments.playrecording jingle_bells"])
        # Once pasted, Rust lists these keys as used; that must not count as a conflict.
        with open(self.rust / "cfg/keys.cfg", "a") as f:
            f.write(copied[0] + "\n")
        with mock.patch.object(self.mod.messagebox, "askyesno") as ask:
            a.copy_bind(self.song("silent_night"))
        ask.assert_not_called()
        again = Library(self.lib.folder, self.lib.config_file)
        self.assertEqual([e[1] for e in again.setlist], ["o", "i"])
        self.press("jingle_bells", 10)
        self.assertEqual(names(), ["silent_night"])

    def test_band_window_and_share(self):
        a, song = self.app, self.song("jingle_bells")
        window = self.mod.BandWindow(a, song)
        window.add_player()
        window.vars[1][0].set("Bob")
        window.add_player()
        self.assertEqual([p[1] for p in window.lineup][3:], ["Acoustic Guitar", "Junkyard Drum Kit"])
        window.copy_part(1)
        self.assertEqual(self.root.clipboard_get(), "instruments.playrecording jingle_bells_band2_trumpet")
        part = self.rust / "instruments/jingle_bells_band2_trumpet.mid"
        before = part.read_bytes()
        window.vars[1][2].set("Harmony")
        window.change(1)
        window.copy_part(1)
        self.assertNotEqual(part.read_bytes(), before)  # a new lineup replaces the old part
        window.copy_list()
        self.assertIn("click Copy on your line", self.root.clipboard_get())
        self.assertIn("Bob (Plumber's Trumpet, Harmony)", self.root.clipboard_get())
        window.hear_all()
        self.assertEqual(a.player.state, "playing")
        window.close()
        self.assertEqual(a.player.state, "stopped")

        self.press("silent_night", 10)
        target = Path(self.tmp.name) / "out.zip"
        with mock.patch.object(self.mod.messagebox, "showinfo"):
            a.write_share([song, self.song("silent_night")], target, self.root)
        self.assertFalse(target.with_suffix(".part").exists())
        with zipfile.ZipFile(target) as z:
            names = z.namelist()
            z.extractall(Path(self.tmp.name) / "friend")
        self.assertFalse([n for n in names if "config" in n or "Beat" in n])
        self.assertEqual(sum("Without the app/instruments" in n for n in names), 5)
        friend = Path(self.tmp.name) / "friend/Rust Jukebox"
        self.assertNotIn(str(self.rust), "".join(p.read_text("utf8") for p in friend.glob("*.json")))
        got = Library(friend / "library", friend / "config.json")
        songs = {s.key: s for s in got.songs()}
        self.assertEqual(sorted(s.name for s in songs.values()), ["jingle_bells", "silent_night"])
        lineup = got.bands[song.key]
        self.assertEqual(got.part_name(songs[song.key], lineup, 1), "jingle_bells_band2_trumpet")
        self.assertEqual(got.render_part(songs[song.key], lineup, 1), self.lib.render_part(song, lineup, 1))

    def test_double_click_on_a_button_acts_once(self):
        self.press("jingle_bells", 10, double=True)
        self.assertEqual(len(self.lib.setlist), 1)
        self.press("jingle_bells", self.button("band"), double=True)
        windows = [w for w in self.root.winfo_children() if isinstance(w, tk.Toplevel)]
        self.assertEqual(len(windows), 1)
        self.assertEqual(self.lib.bands, {})  # only looking does not save a lineup
        self.app.open_band(self.song("silent_night"))
        self.assertEqual(len([w for w in self.root.winfo_children() if isinstance(w, tk.Toplevel)]), 1)

    def test_moved_file_keeps_command_setlist_and_band(self):
        a, song = self.app, self.song("jingle_bells")
        a.toggle_star(song)
        self.lib.bands[song.key] = [["Bob", "Pan Flute", "Auto"]]
        (self.lib.folder / "Pop").mkdir()
        song.path.rename(self.lib.folder / "Pop/Jingle Bells.mid")
        a.reload_if_changed()
        self.wait()
        moved = self.song("jingle_bells")
        self.assertEqual((moved.genre, [e[0] for e in self.lib.setlist]), ("Pop", [moved.key]))
        self.assertEqual(list(self.lib.bands), [moved.key])

    def test_new_copy_of_the_app_recognises_its_files(self):
        song = self.song("silent_night")
        self.assertTrue(self.lib.install(song, "Pan Flute"))
        self.lib.config["installed"].clear()  # as after unpacking a newer package
        song.path.write_bytes((EXAMPLES / "Classical/Ode to Joy.mid").read_bytes())
        self.lib._last = (None, None)
        self.assertTrue(self.lib.install(song, "Pan Flute"))

    def test_same_folder_spelled_differently(self):
        song, target = self.song("silent_night"), self.rust / "instruments/silent_night.mid"
        self.lib.install(song, "Wheelbarrow Piano")
        target.write_bytes(b"old version without mark")
        self.lib.config["rust"] = str(self.rust).upper().replace("\\", "/")
        song.path.write_bytes(song.path.read_bytes() + b" ")
        self.assertTrue(self.lib.install(song, "Wheelbarrow Piano"))

    def test_broken_settings_do_not_stop_the_app(self):
        base = Path(self.tmp.name) / "broken"
        base.mkdir()
        for name, text in (("config", "[]"), ("index", "{oops"), ("setlist", '{"songs": [["x"]], "bands": {"a": [["b", "Kazoo", "Auto"]]}}')):
            (base / f"{name}.json").write_text(text)
        got = Library(base / "library", base / "config.json", EXAMPLES)
        self.assertEqual((len(got.songs()), got.setlist, got.bands), (6, [], {}))  # and starts with the examples

    def test_bad_bind_key(self):
        self.root.clipboard_clear()
        self.root.clipboard_append("before")
        for key in ("", "k; quit", "k l"):
            self.app.key.set(key)
            self.app.copy_bind(self.song("silent_night"))
        self.assertEqual(self.root.clipboard_get(), "before")

    def test_never_overwrites_foreign_file(self):
        mine = self.rust / "instruments/silent_night_guitar.mid"
        mine.parent.mkdir()
        mine.write_bytes(b"user file")
        with self.assertRaises(OSError):
            self.lib.install(self.song("silent_night"), "Acoustic Guitar")
        self.assertEqual(mine.read_bytes(), b"user file")


if __name__ == "__main__":
    unittest.main()
