"""The song list and the category list, drawn on canvases."""
import tkinter as tk
from tkinter import font, ttk

from .theme import (ACCENT, ALL, BG, BUTTON, BUTTON_HOVER, DIM, FG, GENRES, HOVER, OFF, PANEL, SELECTED, SETLIST,
                    STAR)
from .library import MY_SONGS


class SongList(tk.Canvas):
    """A list that draws only the visible rows, so ten thousand songs stay fast."""

    def __init__(self, parent, app, scale):
        super().__init__(parent, bg=PANEL, highlightthickness=0, takefocus=1)
        self.app, self.px = app, lambda v: round(v * scale)
        self.row_height = self.px(38)
        self.rows, self.top, self.selected, self.hover = [], 0, None, (None, None)
        self.font = font.Font(family="Segoe UI", size=11)
        self.small = font.Font(family="Segoe UI", size=9)
        self.icon = font.Font(family="Segoe UI Emoji", size=13)
        self.bar = ttk.Scrollbar(parent, command=self.yview_rows)
        self.bind("<Configure>", lambda e: self.draw())
        self.bind("<MouseWheel>", lambda e: self.scroll_to(self.top - e.delta / 120 * 3))
        self.bind("<Motion>", lambda e: self.set_hover(self.hit(e.x, e.y)))
        self.bind("<Leave>", lambda e: self.set_hover((None, None)))
        self.bind("<Button-1>", lambda e: self.click(e, False))
        self.bind("<Double-Button-1>", lambda e: self.click(e, True))
        self.bind("<Up>", lambda e: self.move(-1))
        self.bind("<Down>", lambda e: self.move(1))
        self.bind("<Prior>", lambda e: self.move(-10))
        self.bind("<Next>", lambda e: self.move(10))
        self.bind("<Return>", lambda e: self.selected and app.copy_play(self.selected))
        self.bind("<space>", lambda e: app.toggle())

    def buttons(self):
        """[(action, label, left, right)] in window coordinates."""
        out, right = [], self.winfo_width() - self.px(10)
        for action, label, width in (("tune", "Right-click tune", 112), ("bind", "Bind to {}", 98),
                                     ("band", "Band", 54), ("copy", "Copy", 54)):
            out.append((action, label, right - self.px(width), right))
            right -= self.px(width + 6)
        return out

    def visible(self):
        return max(1, self.winfo_height() // self.row_height)

    def set_rows(self, rows):
        self.rows, self.top = rows, 0
        if self.selected not in rows:
            self.selected = rows[0] if rows else None
        elif self.selected:
            self.show(self.selected)
        self.draw()

    def show(self, song):
        i = self.rows.index(song)
        if not self.top <= i < self.top + self.visible():
            self.top = i - self.visible() // 2
        self.scroll_to(self.top)

    def scroll_to(self, top):
        self.top = int(max(0, min(top, len(self.rows) - self.visible())))
        self.draw()

    def yview_rows(self, kind, amount, unit=None):
        if kind == "moveto":
            self.scroll_to(float(amount) * len(self.rows))
        else:
            self.scroll_to(self.top + int(amount) * (self.visible() if unit == "pages" else 1))

    def move(self, step):
        if self.rows:
            i = self.rows.index(self.selected) if self.selected in self.rows else 0
            self.select(self.rows[max(0, min(len(self.rows) - 1, i + step))])

    def select(self, song):
        self.selected = song
        self.show(song)
        self.app.show_command()

    def hit(self, x, y):
        """(song, button action or None) under the pointer."""
        i = self.top + y // self.row_height
        if not 0 <= i < len(self.rows):
            return None, None
        if x < self.px(34):
            return self.rows[i], "star"
        return self.rows[i], next((a for a, _, left, right in self.buttons() if left <= x <= right), None)

    def set_hover(self, hover):
        if hover != self.hover:
            self.hover = hover
            self.configure(cursor="hand2" if hover[1] else "")
            self.draw()

    def click(self, event, double):
        self.focus_set()
        song, action = self.hit(event.x, event.y)
        if not song:
            return
        self.select(song)
        if action and double:
            return  # the first click of the pair already did it
        if action:
            {"copy": self.app.copy_play, "bind": self.app.copy_bind, "tune": self.app.copy_autoplay,
             "band": self.app.open_band, "star": self.app.toggle_star}[action](song)
        elif double:
            self.app.preview(song)
        else:
            self.app.single_click(song)

    def fit(self, text, use, width):
        if use.measure(text) <= width:
            return text
        while text and use.measure(text + "…") > width:
            text = text[:-1]
        return text + "…"

    def draw(self):
        self.delete("all")
        px, h, width = self.px, self.row_height, self.winfo_width()
        buttons = self.buttons()
        length_x = buttons[-1][2] - px(14)
        made_x = length_x - px(172)
        player, instrument = self.app.player, self.app.instrument.get()
        for i, song in enumerate(self.rows[self.top:self.top + self.visible() + 1]):
            y, mid = i * h, i * h + h // 2
            icon, colour = self.app.look(song.genre)
            usable, over = song.plays_on(instrument), self.hover[0] is song
            if song is self.selected or over:
                self.create_rectangle(0, y, width, y + h, width=0, fill=SELECTED if song is self.selected else HOVER)
            self.create_rectangle(0, y + 1, px(5), y + h - 1, width=0, fill=colour)
            starred = self.app.entry(song) is not None
            star_hot = over and self.hover[1] == "star"
            self.create_text(px(21), mid, text="★" if starred else "☆", font=self.icon,
                             fill=STAR if starred or star_hot else OFF)
            if player.song is song:
                icon = "▶" if player.state == "playing" else "⏸"
            self.create_text(px(49), mid, text=icon, font=self.icon, fill=colour)
            self.create_text(px(70), mid - px(7), anchor="w", font=self.font, fill=FG if usable else OFF,
                             text=self.fit(song.title, self.font, made_x - px(80)))
            self.create_text(px(70), mid + px(10), anchor="w", font=self.small, fill=colour if usable else OFF,
                             text=song.genre)
            self.create_text(made_x, mid, anchor="w", font=self.small, fill=DIM if usable else OFF, text=song.made_for)
            length = "" if song.seconds is None else f"{song.seconds // 60}:{song.seconds % 60:02}"
            self.create_text(length_x, mid, anchor="e", font=self.small, fill=DIM if usable else OFF,
                             text=length if usable else "no part")
            key = self.app.key_for(song).upper() or "?"
            for action, label, left, right in buttons:
                if not usable and action != "band":
                    continue
                hot = over and self.hover[1] == action
                fill = (ACCENT if action == "copy" else BUTTON_HOVER) if hot else BUTTON
                self.create_rectangle(left, y + px(6), right, y + h - px(6), width=0, fill=fill)
                self.create_text((left + right) // 2, mid, text=label.format(key), font=self.small, fill=FG)
        if not self.rows:
            self.create_text(width // 2, px(60), text="Click the ☆ next to a song to put it here."
                             if self.app.genre == SETLIST and not self.app.lib.setlist else "No songs match.", font=self.font, fill=DIM)
        n = len(self.rows) or 1
        self.bar.set(self.top / n, min(1, (self.top + self.visible()) / n))


class Sidebar(tk.Canvas):
    def __init__(self, parent, app, scale):
        self.px = lambda v: round(v * scale)
        super().__init__(parent, bg=BG, highlightthickness=0, width=self.px(206))
        self.app, self.names, self.counts, self.hover = app, [], {}, None
        self.font = font.Font(family="Segoe UI", size=10)
        self.small = font.Font(family="Segoe UI", size=9)
        self.icon = font.Font(family="Segoe UI Emoji", size=12)
        self.bind("<Button-1>", lambda e: self.at(e) and app.set_genre(self.at(e)))
        self.bind("<Motion>", lambda e: self.set_hover(self.at(e)))
        self.bind("<Leave>", lambda e: self.set_hover(None))
        self.bind("<MouseWheel>", lambda e: self.yview_scroll(-e.delta // 120, "units"))
        self.configure(yscrollincrement=self.px(27))

    def set_counts(self, counts):
        own = [g for g in GENRES if g in (SETLIST, ALL, MY_SONGS) or counts.get(g)]
        others = sorted(g for g in counts if g not in GENRES)
        new = [g for g in others if not self.app.is_big(g)]  # folders the user made
        big = [g for g in others if self.app.is_big(g)]
        self.names, self.counts = own + new + ([None] + big if big else []), counts
        self.draw()

    def at(self, event):
        i = int(self.canvasy(event.y) // self.px(27))
        return self.names[i] if 0 <= i < len(self.names) else None

    def set_hover(self, name):
        if name != self.hover:
            self.hover = name
            self.configure(cursor="hand2" if name else "")
            self.draw()

    def draw(self):
        self.delete("all")
        px, h, width = self.px, self.px(27), self.px(206)
        for i, name in enumerate(self.names):
            y, mid = i * h, i * h + h // 2
            if name is None:
                self.create_text(px(10), mid + px(3), anchor="w", font=self.small, fill=DIM, text="Big collections")
                continue
            icon, colour = self.app.look(name)
            chosen = name == self.app.genre
            if chosen or name == self.hover:
                self.create_rectangle(0, y + 1, width, y + h - 1, width=0, fill=SELECTED if chosen else PANEL)
            if chosen:
                self.create_rectangle(0, y + 1, px(4), y + h - 1, width=0, fill=colour)
            self.create_text(px(21), mid, text=icon, font=self.icon, fill=colour)
            self.create_text(px(40), mid, anchor="w", font=self.font, fill=colour, text=name)
            self.create_text(width - px(8), mid, anchor="e", font=self.small, fill=DIM, text=self.counts.get(name, 0))
        self.configure(scrollregion=(0, 0, width, h * len(self.names)))
