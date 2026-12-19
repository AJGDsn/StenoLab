# ui/toolbar.py
"""
Top toolbar.

All buttons are the same: square icon-only buttons with a clear hover
background, grouped left-to-right and separated by a thin vertical rule.
Tooltips supply the full label + keyboard shortcut so the toolbar stays
compact even on small windows.

Layout:

    [open] [save]   |   [add] [edit] [find] [bookmark]   …spacer…   [undo] [redo]

On the PC the icons come from the Windows icon font (see
theme.icon_font_family), so they share one style and follow the theme
colours; plain Unicode glyphs stand in if that font is missing.  A Mac has
no such font and its emoji do not follow the theme, so there the icons are
drawn as shapes (ui/toolbar_icons.py).
"""
import tkinter as tk
from tkinter import ttk

from ui import shortcuts
from ui.theme import icon_font_family
from ui.toolbar_icons import IconButton
from ui.tooltip import Tooltip


# (icon-font glyph, fallback glyph, callback_key, tooltip, shortcut key,
#  [optional attr_name to expose on toolbar]).  The tooltip adds the
#  shortcut as the platform writes it: ⌘S on a Mac, Ctrl+S on the PC.
REDO = object()   # Shift-Cmd-Z on a Mac, Ctrl+Y on the PC

_FILE_GROUP = [
    ("", "📂", "open", "Open Dictionary", "o", None),  # FolderOpen
    ("", "💾", "save", "Save Dictionary", "s", "_save_btn"),  # Save
]
_ACTION_GROUP = [
    ("", "＋", "add", "Add Entry", "n", None),  # Add
    ("", "✎", "edit", "Edit Entry", "e", None),  # Edit
    ("", "⌕", "find", "Find & Replace", "f", None),  # Search
    ("", "★", "bookmarks", "Toggle Bookmark", "b", None),  # FavoriteStar
]
_HISTORY_GROUP = [
    ("", "↶", "undo", "Undo", "z", "_undo_btn"),  # Undo
    ("", "↷", "redo", "Redo", REDO, "_redo_btn"),  # Redo
]


class Toolbar(ttk.Frame):
    def __init__(self, parent, callbacks=None):
        super().__init__(parent, style="Toolbar.TFrame", padding=(0, 0))
        self.callbacks = callbacks or {}
        self.tooltips = {}
        self.buttons = {}
        self._build()

    def _build(self):
        self._add_group(_FILE_GROUP, side=tk.LEFT, first=True)
        self._add_separator(side=tk.LEFT)
        self._add_group(_ACTION_GROUP, side=tk.LEFT)

        # History pinned to the right
        self._add_group(_HISTORY_GROUP, side=tk.RIGHT, first=True)

    def _add_group(self, definitions, *, side, first=False):
        group = ttk.Frame(self, style="ToolbarGroup.TFrame")
        group.pack(side=side, padx=(0 if first else 0, 0))
        drawn = shortcuts.is_mac(self)
        use_icon_font = icon_font_family() != "Segoe UI Symbol"
        for i, (glyph, fallback, key, name, shortcut, attr) in enumerate(definitions):
            if drawn:
                btn = IconButton(group, key, command=lambda k=key: self._trigger(k))
            else:
                btn = ttk.Button(
                    group,
                    text=glyph if use_icon_font else fallback,
                    style="ToolbarIcon.TButton",
                    command=lambda k=key: self._trigger(k),
                    takefocus=False,
                )
            self.buttons[key] = btn
            btn.pack(side=tk.LEFT, padx=(0 if i == 0 else 1, 0))
            keys = (shortcuts.redo_label(self) if shortcut is REDO
                    else shortcuts.label(self, shortcut))
            self.tooltips[key] = Tooltip(btn, f"{name}  ({keys})")
            if attr:
                setattr(self, attr, btn)
                # Save / Undo / Redo all start disabled — main.py drives them.
                btn.configure(state="disabled")

    def _add_separator(self, *, side):
        sep = ttk.Frame(self, width=1, style="ToolbarSeparator.TFrame")
        sep.pack(side=side, padx=7, pady=5, fill=tk.Y)

    # ------------------------------------------------------------------
    def _trigger(self, key):
        fn = self.callbacks.get(key)
        if callable(fn):
            fn()

    def refresh_undo_redo(self, can_undo: bool, can_redo: bool) -> None:
        self._undo_btn.configure(state="normal" if can_undo else "disabled")
        self._redo_btn.configure(state="normal" if can_redo else "disabled")

    def set_save_enabled(self, enabled: bool) -> None:
        if hasattr(self, "_save_btn"):
            self._save_btn.configure(state="normal" if enabled else "disabled")
