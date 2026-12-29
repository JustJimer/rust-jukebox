"""Read MIDI files and re-arrange them for a single Rust instrument. Standard library only."""
import re
from collections import namedtuple

Note = namedtuple("Note", "start end pitch vel channel")  # start/end in seconds

# name -> file suffix, lowest note, highest note, notes at once, General MIDI sound for preview, voice to keep
# Ranges are from https://rust.wiki/instruments (extracted there from the game files).
Instrument = namedtuple("Instrument", "suffix low high voices program lead")
INSTRUMENTS = {
    "Wheelbarrow Piano": Instrument("", 21, 108, 10, 0, "high"),
    "Acoustic Guitar": Instrument("guitar", 40, 83, 3, 24, "high"),
    "Jerry Can Guitar": Instrument("jerrycan", 40, 83, 3, 25, "high"),
    "Xylobone": Instrument("xylo", 60, 96, 3, 13, "high"),
    "Pan Flute": Instrument("flute", 60, 95, 1, 75, "high"),
    "Plumber's Trumpet": Instrument("trumpet", 46, 90, 1, 56, "high"),
    "Shovel Bass": Instrument("bass", 28, 63, 1, 33, "low"),
    "Sousaphone": Instrument("sousa", 29, 48, 1, 58, "low"),
    "Junkyard Drum Kit": Instrument("drums", 0, 127, 10, 0, "drums"),
}
DRUM_CHANNEL = 9
MARK = b"Made by Rust Jukebox"  # written into our files, so a later copy of the app recognises them


class MidiError(ValueError):
    pass


def _varlen(data, i):
    value = 0
    while True:
        b = data[i]
        i += 1
        value = value << 7 | b & 0x7F
        if b < 0x80:
            return value, i


def _track_events(data):
    """Yield (tick, kind, channel, a, b); kind is 'on', 'off', 'pedal' or 'tempo'."""
    i = tick = status = 0
    try:
        while i < len(data):
            delta, i = _varlen(data, i)
            tick += delta
            if data[i] >= 0x80:
                status = data[i]
                i += 1
            if status == 0xFF:
                kind = data[i]
                size, i = _varlen(data, i + 1)
                if kind == 0x51 and size == 3:
                    yield tick, "tempo", 0, int.from_bytes(data[i:i + 3], "big"), 0
                if kind == 0x2F:
                    return
                i += size
            elif status in (0xF0, 0xF7):
                size, i = _varlen(data, i)
                i += size
            elif status >= 0x80:
                high, channel = status & 0xF0, status & 0x0F
                a = data[i] & 0x7F
                b = 0 if high in (0xC0, 0xD0) else data[i + 1] & 0x7F
                i += 1 if high in (0xC0, 0xD0) else 2
                if high == 0x90 and b:
                    yield tick, "on", channel, a, b
                elif high in (0x80, 0x90):
                    yield tick, "off", channel, a, 0
                elif high == 0xB0 and a == 64:
                    yield tick, "pedal", channel, b, 0
            else:
                raise MidiError("damaged MIDI data")
    except IndexError:
        return  # truncated track: keep what was readable


def read_notes(data):
    """Return the notes of a MIDI file, sorted by start, in real time (all tempo changes applied)."""
    head = data.find(b"MThd")
    if head < 0 or len(data) < head + 14:
        raise MidiError("this is not a MIDI file")
    division = int.from_bytes(data[head + 12:head + 14], "big")
    i = head + 8 + int.from_bytes(data[head + 4:head + 8], "big")
    events = []
    while i + 8 <= len(data):
        size = int.from_bytes(data[i + 4:i + 8], "big")
        if data[i:i + 4] == b"MTrk":
            events += _track_events(data[i + 8:i + 8 + size])
        i += 8 + size
    # At the same tick: tempo first, then note ends, then pedal, then note starts.
    order = {"tempo": 0, "off": 1, "pedal": 2, "on": 3}
    events.sort(key=lambda e: (e[0], order[e[1]]))

    if division & 0x8000:
        fixed = 1 / ((256 - (division >> 8)) * (division & 0xFF or 1))
    else:
        fixed = None
    per_tick = fixed or 0.5 / (division or 480)
    now, last = 0.0, 0
    sounding, held, pedal, notes = {}, {}, set(), []

    def finish(key, end):
        for start, vel in sounding.pop(key, ()):
            notes.append(Note(start, max(end, start + 0.03), key[1], vel, key[0]))

    for tick, kind, channel, a, b in events:
        now += (tick - last) * per_tick
        last = tick
        key = (channel, a)
        if kind == "tempo" and not fixed:
            per_tick = a / 1e6 / (division or 480)
        elif kind == "on":
            finish(key, now)
            held.get(channel, set()).discard(a)
            sounding[key] = [(now, b)]
        elif kind == "off":
            if channel in pedal:
                held.setdefault(channel, set()).add(a)
            else:
                finish(key, now)
        elif kind == "pedal":
            if a >= 64:
                pedal.add(channel)
            elif channel in pedal:
                pedal.discard(channel)
                for pitch in held.pop(channel, ()):
                    finish((channel, pitch), now)
    for key in list(sounding):
        finish(key, now)
    if not notes:
        raise MidiError("this MIDI file contains no notes")
    return sorted(notes)


def arrange(notes, instrument, all_drums=False, start=None):
    """Turn a full song into something one Rust instrument can play. May return [] (e.g. no drum part).

    all_drums: the file is a drum part whatever its channels say (many files made for Rust are).
    start: moment of the song that becomes 0; by default the first note played."""
    if instrument.lead == "drums":
        picked = [n for n in notes if all_drums or n.channel == DRUM_CHANNEL]
    else:
        picked = [n for n in notes if n.channel != DRUM_CHANNEL]
        picked = _fit_range(picked, instrument.low, instrument.high)
        picked = _limit_voices(picked, instrument.voices, instrument.lead)
    if not picked:
        return []
    first = min(n.start for n in picked) if start is None else start  # no waiting for silence
    return [n._replace(start=n.start - first, end=n.end - first) for n in picked]


def _fit_range(notes, low, high):
    """Move the whole song by octaves to fit best, then fold the remaining outliers in."""
    def inside(shift):
        return sum(low <= n.pitch + shift <= high for n in notes)
    shift = max(range(-48, 49, 12), key=lambda s: (inside(s), -abs(s)))
    out = []
    for n in notes:
        p = n.pitch + shift
        while p < low:
            p += 12
        while p > high:
            p -= 12
        out.append(n._replace(pitch=p))
    return out


def _limit_voices(notes, voices, lead):
    """Keep at most `voices` notes sounding, favouring the melody (or the bass line)."""
    sign = 1 if lead == "high" else -1
    chords = []
    for n in sorted(notes):
        if chords and n.start - chords[-1][0].start < 0.03:
            chords[-1].append(n)
        else:
            chords.append([n])
    out, active = [], []  # active holds indexes into out
    for chord in chords:
        start = chord[0].start
        unique = {}
        for n in chord:
            old = unique.get(n.pitch)
            if old is None or n.end > old.end:
                unique[n.pitch] = n
        ranked = sorted(unique.values(), key=lambda n: -sign * n.pitch)
        if len(ranked) > voices:
            # melody first, then the opposite end for harmony, then inner voices
            ranked = [ranked[0]] + ([ranked[-1]] if voices > 1 else []) + ranked[1:-1]
            ranked = ranked[:voices]
        for i in active:
            if start < out[i].end <= start + 0.01:
                out[i] = out[i]._replace(end=start)
        active = [i for i in active if out[i].end > start]
        for n in ranked:
            for i in [i for i in active if out[i].pitch == n.pitch]:
                out[i] = out[i]._replace(end=start)
                active.remove(i)
            if len(active) >= voices:
                if voices == 1:
                    # A lead note keeps sounding over accompaniment, but not for ever.
                    lead_note = out[active[0]]
                    if sign * (lead_note.pitch - n.pitch) > 4 and start - lead_note.start < 0.6:
                        continue
                oldest = min(active, key=lambda i: out[i].start)
                out[oldest] = out[oldest]._replace(end=start)
                active.remove(oldest)
            out.append(n._replace(start=start, end=max(n.end, start + 0.03)))
            active.append(len(out) - 1)
    return [n for n in out if n.end - n.start > 0.005]


def write_midi(notes, program=0, drums=False):
    """Write notes for one instrument as a MIDI file."""
    return write_tracks([(notes, program, DRUM_CHANNEL if drums else 0)])


def write_tracks(parts):
    """Write [(notes, program, channel)] as a plain single-track MIDI file (1 tick = 1 ms, 120 bpm)."""
    events = []
    track = bytearray(b"\x00\xff\x51\x03" + (500000).to_bytes(3, "big"))
    track += b"\x00\xff\x01" + bytes((len(MARK),)) + MARK
    for notes, program, channel in parts:
        if channel != DRUM_CHANNEL:
            track += bytes((0, 0xC0 | channel, program))
        for n in notes:
            start = round(n.start * 1000)
            end = max(start + 1, round(n.end * 1000))
            events.append((start, 1, bytes((0x90 | channel, n.pitch, n.vel))))
            events.append((end, 0, bytes((0x80 | channel, n.pitch, 0))))
    events.sort()
    last = 0
    for tick, _, message in events:
        track += _encode(tick - last) + message
        last = tick
    track += b"\x00\xff\x2f\x00"
    head = b"MThd" + (6).to_bytes(4, "big") + bytes((0, 0, 0, 1)) + (500).to_bytes(2, "big")
    return bytes(head + b"MTrk" + len(track).to_bytes(4, "big") + track)


def _encode(value):
    out = [value & 0x7F]
    while value := value >> 7:
        out.append(value & 0x7F | 0x80)
    return bytes(reversed(out))


_CYRILLIC = dict(zip("абвгдеёжзийклмнопрстуфхцчшщъыьэюяіїєґ",
    "a b v g d e e zh z i y k l m n o p r s t u f h ts ch sh sch _ y _ e yu ya i yi ye g".split()))


def command_name(title):
    """'Jingle Bells (Epic)' -> 'jingle_bells_epic': safe to type in the Rust console."""
    text = "".join(_CYRILLIC.get(c, c).replace("_", "") if c in _CYRILLIC else c for c in title.lower())
    text = re.sub("['`’]", "", text)
    name = re.sub(r"[^a-z0-9]+", "_", text).strip("_")[:40].strip("_") or "song"
    # Windows cannot create files called con.mid, aux.mid, com1.mid and so on.
    return f"{name}_song" if re.fullmatch(r"con|prn|aux|nul|(com|lpt)\d", name) else name
