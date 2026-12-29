"""Colours, icons and other fixed choices of the interface."""

from .library import MY_SONGS

KEYS = "k o i u f2 f3 f4 f5 f6 f8 f9 f10 f11 insert home end delete".split()
BG, PANEL, HOVER, SELECTED = "#1e1d1b", "#2b2926", "#34312d", "#453c36"
BUTTON, BUTTON_HOVER, FG, DIM, OFF, ACCENT = "#45413c", "#5d5750", "#ece5dc", "#a39a8f", "#716a62", "#cd412b"
ALL, ANY_MADE, SETLIST = "All songs", "Any instrument", "Setlist"
STAR = "#ffd54a"

# genre: (icon, colour)
GENRES = {
    SETLIST: ("★", STAR), ALL: ("♫", FG), MY_SONGS: ("📁", "#e0c9a6"), "New Year": ("🎄", "#4fd07a"), "Popular": ("🔥", "#ff7a3d"),
    "Rock & Metal": ("🎸", "#f0524f"), "Pop": ("🎤", "#ff7eb6"), "Hip Hop": ("🎧", "#b98cff"),
    "Electronic": ("⚡", "#38d6e8"), "Jazz & Soul": ("🎷", "#e8a33d"), "Classical": ("🎻", "#d9b98a"),
    "Movies & TV": ("🎬", "#6fa8ff"), "Video Games": ("🎮", "#7ddc4a"), "Anime": ("🌸", "#ff9ecf"),
    "Latin & Reggae": ("🌴", "#2fc7a0"), "Folk & Country": ("🌾", "#d8c04a"), "Russian": ("🐻", "#ff8f8f"),
    "Anthems & Marches": ("🏳", "#a9c1d9"), "Relaxing": ("🌙", "#9fb4ff"), "Memes": ("😂", "#ffe04a"),
    "Other": ("♪", "#b5aca1"),
}
UNKNOWN = ("♪", "#b5aca1")  # look of folders the user made
