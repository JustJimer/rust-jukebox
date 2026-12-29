"""Split one song into parts for several players."""
from bisect import bisect_right
from collections import defaultdict

from .midi import DRUM_CHANNEL, INSTRUMENTS, arrange, write_tracks

ROLES = ("Auto", "Melody", "Harmony", "Chords", "Bass", "Drums")
DOUBLE = "Melody (double)"  # given to a player who would otherwise have nothing to play


def split(notes, players, all_drums=False):
    """players: [(instrument, role)]. Returns [(role, notes ready for that instrument)].

    All parts share one clock, so they fit together when everybody starts at the same moment.
    """
    drums = [n for n in notes if all_drums or n.channel == DRUM_CHANNEL]
    tune = [] if all_drums else [n for n in notes if n.channel != DRUM_CHANNEL]
    roles = _roles(players)
    melody_channel, bass_channel = _find_channels(tune)
    parts = {"Drums": drums}
    rest = tune

    if "Bass" in roles:
        parts["Bass"] = ([n for n in rest if n.channel == bass_channel] if bass_channel is not None
                         else _line([n for n in rest if n.pitch < 60], -1))
        rest = _without(rest, parts["Bass"])
    if melody_channel is not None:
        melody = [n for n in tune if n.channel == melody_channel]
        # When the singer rests, the top line of the others takes over.
        others = _line([n for n in rest if n.channel != melody_channel and n.pitch >= 55], 1)
        melody = sorted(melody + _in_gaps(others, melody, 3.0))
    else:
        melody = _line([n for n in tune if n.pitch >= 55] or tune, 1)
    if "Melody" in roles:
        parts["Melody"] = melody
        rest = _without(rest, melody)
    if "Harmony" in roles:
        parts["Harmony"] = _line([n for n in rest if n.pitch >= 50], 1)
        rest = _without(rest, parts["Harmony"])

    chords = _share_out(rest, [players[i][0] for i, r in enumerate(roles) if r == "Chords"])
    start = min((n.start for n in (drums + tune)), default=0)
    out = []
    for (instrument, _), role in zip(players, roles):
        spec = INSTRUMENTS[instrument]
        part = chords.pop(0) if role == "Chords" else parts[role]
        if spec.lead == "drums":
            role, part = "Drums", drums
        elif role == "Drums" or len(part) < 8:
            role, part = DOUBLE, melody
        out.append((role, arrange(part, spec, all_drums, start)))
    return out


def together(parts, players):
    """MIDI bytes of the whole band, for preview."""
    tracks, channel = [], 0
    for (instrument, _), (_, notes) in zip(players, parts):
        spec = INSTRUMENTS[instrument]
        if spec.lead == "drums":
            tracks.append((notes, 0, DRUM_CHANNEL))
        else:
            tracks.append((notes, spec.program, channel))
            channel += 2 if channel == DRUM_CHANNEL - 1 else 1
    return write_tracks(tracks)


def _roles(players):
    roles = [role for _, role in players]
    auto = [i for i, r in enumerate(roles) if r == "Auto"]
    for i in list(auto):
        lead = INSTRUMENTS[players[i][0]].lead
        if lead == "drums":
            roles[i] = "Drums"
        elif lead == "low":
            roles[i] = "Bass"
        elif INSTRUMENTS[players[i][0]].voices == 1:
            roles[i] = "Harmony" if "Melody" in roles and "Harmony" not in roles else "Melody"
        else:
            continue
        auto.remove(i)
    # Without a wind player, the smaller of several chord instruments takes the tune.
    if "Melody" not in roles and len(auto) > 1:
        lead = min(auto, key=lambda i: (INSTRUMENTS[players[i][0]].voices, -INSTRUMENTS[players[i][0]].low, i))
        roles[lead] = "Melody"
        auto.remove(lead)
    for i in auto:
        roles[i] = "Chords"
    return roles


def _find_channels(notes):
    """(melody channel, bass channel) of a multi-instrument file; None where it is not clear."""
    channels = defaultdict(list)
    for n in notes:
        channels[n.channel].append(n)
    channels = {c: ns for c, ns in channels.items() if len(ns) >= 20}
    if len(channels) < 3:
        return None, None
    windows = len({int(n.start // 4) for n in notes})
    melody, bass = [], []
    for c, ns in channels.items():
        pitch = sum(n.pitch for n in ns) / len(ns)
        single = len({round(n.start, 2) for n in ns}) / len(ns)  # 1 = one note at a time
        cover = len({int(n.start // 4) for n in ns}) / windows
        if pitch < 50 and single > 0.8 and cover > 0.4:
            bass.append((cover, c))
        elif 55 <= pitch <= 88 and single > 0.75 and cover > 0.35 and len({n.pitch for n in ns}) >= 5:
            melody.append((cover * single, c))
    return max(melody)[1] if melody else None, max(bass)[1] if bass else None


def _line(notes, sign):
    """The top (sign 1) or bottom (-1) voice, as original notes."""
    out, held, i = [], None, 0
    notes = sorted(notes)
    while i < len(notes):
        j = i
        while j < len(notes) and notes[j].start - notes[i].start < 0.03:
            j += 1
        best = max(notes[i:j], key=lambda n: (sign * n.pitch, n.end))
        # Accompaniment under a held melody note is not part of the melody.
        if not (held and held.end > best.start + 0.02 and sign * (held.pitch - best.pitch) > 4
                and best.start - held.start < 1.0):
            out.append(best)
            held = best
        i = j
    return out


def _in_gaps(candidates, line, gap):
    """Candidates that start where the line is silent for at least `gap` seconds."""
    silences, end = [], 0.0
    for n in sorted(line):
        if n.start - end >= gap:
            silences.append((end, n.start))
        end = max(end, n.end)
    silences.append((end, float("inf")))
    starts = [s for s, _ in silences]
    out = []
    for n in candidates:
        i = bisect_right(starts, n.start) - 1
        if i >= 0 and n.start < silences[i][1] - 0.05:
            out.append(n)
    return out


def _without(notes, used):
    used = set(used)
    return [n for n in notes if n not in used]


def _share_out(notes, instruments):
    """Divide chord notes by pitch, low instruments getting the low notes. Same order as given."""
    count = len(instruments)
    if count < 2 or not notes:
        return [notes] * count
    pitches = sorted(n.pitch for n in notes)
    limits = [pitches[len(pitches) * k // count] for k in range(1, count)]
    bands = [[] for _ in range(count)]
    for n in notes:
        bands[bisect_right(limits, n.pitch)].append(n)
    order = sorted(range(count), key=lambda i: INSTRUMENTS[instruments[i]].low + INSTRUMENTS[instruments[i]].high)
    out = [None] * count
    for band, i in zip(bands, order):
        out[i] = band
    return out
