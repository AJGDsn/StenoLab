# ui/toolbar_icons.py
"""
Toolbar icons drawn as shapes, for the Mac.

A Mac has no Windows icon font, and none of its fonts has a plain folder or
floppy-disk symbol, so the toolbar showed emoji there.  Pictures would not
do either: Tk on a Mac draws an image one pixel per point, so on a Retina
screen it is stretched and soft.  Canvas shapes are drawn at the screen's
full resolution, so these stay sharp, and their colour follows the theme.

Each icon is drawn on a 24-unit grid as outlines in one colour.
"""
import math
import tkinter as tk

from ui.theme import C

GRID = 24          # the grid the shapes below are drawn on
ICON = 18          # points the grid is shown at
WIDTH, HEIGHT = 34, 32
STROKE = 1.5       # line width in points


def _star(cx, cy, outer, inner):
    points = []
    for i in range(10):
        radius = outer if i % 2 == 0 else inner
        angle = math.pi / 2 + i * math.pi / 5
        points += [cx + radius * math.cos(angle), cy - radius * math.sin(angle)]
    return points


def _mirrored(shapes):
    """The same shapes, flipped left to right."""
    flipped = []
    for kind, coords, *options in shapes:
        xs = [GRID - c if i % 2 == 0 else c for i, c in enumerate(coords)]
        if kind == "oval":
            xs = [xs[2], xs[1], xs[0], xs[3]]
        flipped.append((kind, xs, *options))
    return flipped


# (kind, coordinates on the grid[, extra canvas options]); kind is
# "line", "polygon" (closed outline) or "oval".
_UNDO = [   # an arrow back to the left, curving round from below
    ("line", [7, 8.5, 15, 8.5, 20.5, 13.5, 15, 18.5, 8, 18.5], {"smooth": True}),
    ("line", [11, 4.5, 7, 8.5, 11, 12.5]),
]
ICONS = {
    "open": [   # an open folder: its back, and the front flap tipped forward
        ("line", [3, 18, 3, 5, 9, 5, 11, 7, 19, 7, 19, 10]),
        ("polygon", [3, 19, 6.5, 10, 22, 10, 18.5, 19]),
    ],
    "save": [   # a floppy disk: the case, its shutter and its label
        ("polygon", [4, 4, 17, 4, 20, 7, 20, 20, 4, 20]),
        ("polygon", [8, 4, 15, 4, 15, 9, 8, 9]),
        ("polygon", [7.5, 13, 16.5, 13, 16.5, 20, 7.5, 20]),
    ],
    "add": [
        ("line", [12, 5, 12, 19]),
        ("line", [5, 12, 19, 12]),
    ],
    "edit": [   # a pencil
        ("polygon", [16, 3.5, 20.5, 8, 9, 19.5, 4, 20, 4.5, 15]),
        ("line", [13.5, 6, 18, 10.5]),
    ],
    "find": [   # a magnifying glass
        ("oval", [4, 4, 15, 15]),
        ("line", [14, 14, 20, 20], {"width": STROKE * 1.4}),
    ],
    "bookmarks": [
        ("polygon", _star(12, 12.8, 9, 3.8)),
    ],
    "undo": _UNDO,
    "redo": _mirrored(_UNDO),
}


class IconButton(tk.Canvas):
    """A toolbar button that draws its icon.  Looks like the themed icon
    buttons: hover lights it, pressing shows the accent colour, disabled
    greys it.  configure(state=...) works as on a ttk button."""

    def __init__(self, parent, icon, command):
        super().__init__(parent, width=WIDTH, height=HEIGHT, bg=C["bg"],
                         highlightthickness=0, borderwidth=0, takefocus=0)
        self._command = command
        self._state = "normal"
        self._hover = False
        self._pressed = False
        self.create_rectangle(0, 0, WIDTH, HEIGHT, width=0, tags=("face",))
        self._draw(ICONS[icon])
        self.bind("<Enter>", self._on_enter, add="+")
        self.bind("<Leave>", self._on_leave, add="+")
        self.bind("<ButtonPress-1>", self._on_press, add="+")
        self.bind("<ButtonRelease-1>", self._on_release, add="+")
        self._paint()

    def _draw(self, shapes):
        scale = ICON / GRID
        left, top = (WIDTH - ICON) / 2, (HEIGHT - ICON) / 2
        for kind, coords, *extra in shapes:
            points = [(left if i % 2 == 0 else top) + c * scale
                      for i, c in enumerate(coords)]
            options = {"width": STROKE, "tags": ("icon",)}
            options.update(extra[0] if extra else {})
            if kind == "line":
                self.create_line(*points, capstyle="round", joinstyle="round", **options)
            elif kind == "polygon":
                self.create_polygon(*points, fill="", joinstyle="round", **options)
            else:
                self.create_oval(*points, **options)

    # --- state and colours ------------------------------------------------------
    def configure(self, cnf=None, **kw):
        if "state" in kw:
            self._state = kw.pop("state")
            self._paint()
        if cnf or kw:
            return super().configure(cnf, **kw)
        return None

    config = configure

    def _colours(self):
        if self._state == "disabled":
            return C["bg"], C["fg_dim"]
        if self._pressed and self._hover:
            return C["accent"], "white"
        if self._hover:
            return C["accent_soft"], C["accent"]
        return C["bg"], C["fg"]

    def _paint(self):
        face, ink = self._colours()
        super().configure(bg=C["bg"])
        self.itemconfigure("face", fill=face)
        for item in self.find_withtag("icon"):
            if self.type(item) == "line":
                self.itemconfigure(item, fill=ink)
            else:
                self.itemconfigure(item, outline=ink)

    def refresh_theme(self):
        """Called by theme.refresh_theme_recursive after a theme switch."""
        self._paint()

    # --- mouse --------------------------------------------------------------------
    def _on_enter(self, _event=None):
        self._hover = True
        self._paint()

    def _on_leave(self, _event=None):
        self._hover = False
        self._paint()

    def _on_press(self, _event=None):
        if self._state != "disabled":
            self._pressed = True
            self._hover = True
            self._paint()

    def _on_release(self, event):
        was_pressed, self._pressed = self._pressed, False
        inside = 0 <= event.x < self.winfo_width() and 0 <= event.y < self.winfo_height()
        self._hover = inside
        self._paint()
        if was_pressed and inside:
            self.invoke()

    def invoke(self):
        """Run the command, as a click would; nothing while disabled."""
        if self._state != "disabled" and callable(self._command):
            self._command()
