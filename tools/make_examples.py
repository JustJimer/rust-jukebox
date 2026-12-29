"""Write the example songs in examples/.

The melodies are traditional or by composers who died long ago (public domain). The arrangements
below were made for this project and are dedicated to the public domain under CC0 1.0.

Melody: "note:beats", octave 4 unless given, | between bars. Chords: one per bar, or A/B for half and half.
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from rust_jukebox.midi import Note, write_tracks

STEPS = dict(C=0, D=2, E=4, F=5, G=7, A=9, B=11)
OFFSET = {"#": 1, "b": -1, "": 0}

SONGS = {
    # file: (beats per bar, beats per minute, drums, times played, melody, chords)
    "New Year/We Wish You a Merry Christmas": (3, 160, True, 2, """
        D:1 | G:1 G:.5 A:.5 G:.5 F#:.5 | E:1 E:1 E:1 | A:1 A:.5 B:.5 A:.5 G:.5 | F#:1 D:1 D:1
        | B:1 B:.5 C5:.5 B:.5 A:.5 | G:1 E:1 D:.5 D:.5 | E:1 A:1 F#:1 | G:2 D:1
        | G:1 G:1 G:1 | F#:2 F#:1 | G:1 F#:1 E:1 | D:2 A:1
        | B:1 A:1 G:1 | D5:1 D:1 D:.5 D:.5 | E:1 A:1 F#:1 | G:2""",
        "G C A D B Em D G G D Em D G G D G"),
    "New Year/Jingle Bells": (4, 184, True, 1, """
        | D:1 B:1 A:1 G:1 | D:3 D:.5 D:.5 | D:1 B:1 A:1 G:1 | E:4
        | E:1 C5:1 B:1 A:1 | F#:4 | D5:1 D5:1 C5:1 A:1 | B:4
        | D:1 B:1 A:1 G:1 | D:4 | D:1 B:1 A:1 G:1 | E:3 E:1
        | E:1 C5:1 B:1 A:1 | D5:1 D5:1 D5:1 D5:1 | E5:1 D5:1 C5:1 A:1 | G:2 D5:2
        | B:1 B:1 B:2 | B:1 B:1 B:2 | B:1 D5:1 G:1.5 A:.5 | B:4
        | C5:1 C5:1 C5:1.5 C5:.5 | C5:1 B:1 B:1 B:.5 B:.5 | B:1 A:1 A:1 B:1 | A:2 D5:2
        | B:1 B:1 B:2 | B:1 B:1 B:2 | B:1 D5:1 G:1.5 A:.5 | B:4
        | C5:1 C5:1 C5:1.5 C5:.5 | C5:1 B:1 B:1 B:.5 B:.5 | D5:1 D5:1 C5:1 A:1 | G:4""",
        "G G G C Am D D G G G G C Am D D G G G G G C G A D G G G G C G D G"),
    "New Year/Auld Lang Syne": (4, 100, False, 1, """
        D:1 | G:1.5 G:.5 G:1 B:1 | A:1.5 G:.5 A:1 B:1 | G:1.5 G:.5 B:1 D5:1 | E5:3 E5:1
        | D5:1.5 B:.5 B:1 G:1 | A:1.5 G:.5 A:1 B:1 | G:1.5 E:.5 E:1 D:1 | G:3 E5:1
        | D5:1.5 B:.5 B:1 G:1 | A:1.5 G:.5 A:1 E5:1 | D5:1.5 B:.5 B:1 D5:1 | E5:3 E5:1
        | D5:1.5 B:.5 B:1 G:1 | A:1.5 G:.5 A:1 B:1 | G:1.5 E:.5 E:1 D:1 | G:3""",
        "G D G C G D Em G G D G C G D Em G"),
    "New Year/Silent Night": (3, 92, False, 1, """
        | G:1.5 A:.5 G:1 | E:3 | G:1.5 A:.5 G:1 | E:3 | D5:2 D5:1 | B:3 | C5:2 C5:1 | G:3
        | A:2 A:1 | C5:1.5 B:.5 A:1 | G:1.5 A:.5 G:1 | E:3 | A:2 A:1 | C5:1.5 B:.5 A:1 | G:1.5 A:.5 G:1 | E:3
        | D5:2 D5:1 | F5:1.5 D5:.5 B:1 | C5:3 | E5:3 | C5:1 G:1 E:1 | G:1.5 F:.5 D:1 | C:3 | C:3""",
        "C C C C G G C C F F C C F F C C G G C C C G C C"),
    "New Year/Deck the Halls": (4, 160, True, 2, """
        | C5:1.5 Bb:.5 A:1 G:1 | F:1 G:1 A:1 F:1 | G:.5 A:.5 Bb:.5 G:.5 A:1.5 G:.5 | F:1 E:1 F:2
        | C5:1.5 Bb:.5 A:1 G:1 | F:1 G:1 A:1 F:1 | G:.5 A:.5 Bb:.5 G:.5 A:1.5 G:.5 | F:1 E:1 F:2
        | G:1.5 A:.5 Bb:1 G:1 | A:1.5 Bb:.5 C5:1 G:1 | A:.5 B:.5 C5:1 D5:.5 E5:.5 F5:1 | E5:1 D5:1 C5:2
        | C5:1.5 Bb:.5 A:1 G:1 | F:1 G:1 A:1 F:1 | D5:.5 D5:.5 D5:.5 D5:.5 C5:1.5 Bb:.5 | A:1 G:1 F:2""",
        "F F C/F C/F F F C/F C/F C F F/Dm G/C F F Bb/F C/F"),
    "Classical/Ode to Joy": (4, 132, False, 1, """
        | E:1 E:1 F:1 G:1 | G:1 F:1 E:1 D:1 | C:1 C:1 D:1 E:1 | E:1.5 D:.5 D:2
        | E:1 E:1 F:1 G:1 | G:1 F:1 E:1 D:1 | C:1 C:1 D:1 E:1 | D:1.5 C:.5 C:2
        | D:1 D:1 E:1 C:1 | D:1 E:.5 F:.5 E:1 C:1 | D:1 E:.5 F:.5 E:1 D:1 | C:1 D:1 G3:2
        | E:1 E:1 F:1 G:1 | G:1 F:1 E:1 D:1 | C:1 C:1 D:1 E:1 | D:1.5 C:.5 C:2""",
        "C G C C/G C G C G/C G/C G/C G/Am D/G C G C G/C"),
}


def pitch(name):
    letter, sign, octave = re.fullmatch(r"([A-G])([#b]?)(\d?)", name).groups()
    return 12 * (int(octave or 4) + 1) + STEPS[letter] + OFFSET[sign]


def chord(name):
    """(bass note, three upper notes)"""
    letter, sign, minor = re.fullmatch(r"([A-G])([#b]?)(m?)", name).groups()
    root = STEPS[letter] + OFFSET[sign]
    bass = 36 + root if root >= 4 else 48 + root
    return bass, sorted(53 + (root + step - 53) % 12 for step in (0, 3 if minor else 4, 7))


def build(per_bar, bpm, with_drums, times, melody, chords):
    beat = 60 / bpm
    bars = [[(n.split(":")[0], float(n.split(":")[1])) for n in bar.split()] for bar in melody.split("|")]
    pickup, bars = bars[0], bars[1:]
    lead_in = sum(length for _, length in pickup)
    chords = chords.split()
    assert len(chords) == len(bars), (len(chords), len(bars))
    for i, bar in enumerate(bars):
        length = sum(l for _, l in bar)
        assert length == per_bar or i == len(bars) - 1 and length + lead_in == per_bar, (i + 1, length)

    tune, harmony, bass, drums = [], [], [], []

    def add(part, channel, start, length, note, loud):
        part.append(Note(start * beat, (start + length * 0.92) * beat, note, loud, channel))

    at = 0.0
    for _ in range(times):
        for name, length in pickup:
            add(tune, 0, at, length, pitch(name), 96)
            at += length
        for bar, names in zip(bars, chords):
            length = sum(l for _, l in bar)
            t = at
            for name, l in bar:
                add(tune, 0, t, l, pitch(name), 104 if t == at else 96)
                t += l
            half = names.split("/")
            for b in range(int(length)):
                low, upper = chord(half[b * len(half) // per_bar])
                strong = b == 0 or per_bar == 4 and b == 2
                if strong:
                    add(bass, 2, at + b, min(length - b, 2 if per_bar == 4 else 1), low, 84)
                else:
                    for note in upper:
                        add(harmony, 1, at + b, 0.7, note, 60)
                if with_drums:
                    add(drums, 9, at + b, 0.2, 36 if strong else 38, 80 if strong else 56)
                    add(drums, 9, at + b, 0.2, 42, 50)
            at += length
    parts = [(tune, 0, 0), (harmony, 0, 1), (bass, 33, 2)]
    return write_tracks(parts + ([(drums, 0, 9)] if drums else []))


if __name__ == "__main__":
    for name, song in SONGS.items():
        target = ROOT / "examples" / f"{name}.mid"
        target.parent.mkdir(parents=True, exist_ok=True)
        try:
            target.write_bytes(build(*song))
        except AssertionError as e:
            sys.exit(f"{name}: wrong length {e}")
        print(target.relative_to(ROOT))
