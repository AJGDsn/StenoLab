"""
Keyboard shortcuts that follow the platform: Command on a Mac, Ctrl on the PC.

The Ctrl bindings stay on a Mac as well, so nothing that worked before stops.
"""

# Tk on a Mac reports the Command key as this state bit.  On Windows the
# same bit is a lock key (Num Lock), so it only means Command on a Mac.
COMMAND_STATE = 0x8


def is_mac(widget) -> bool:
    """True when Tk draws with the Mac's own windowing system."""
    return widget.tk.call("tk", "windowingsystem") == "aqua"


def bind(widget, key, handler, *, shift=False, add=None):
    """Bind Ctrl+key and, on a Mac, Command+key to handler.  With shift, the
    key is the shifted letter (Ctrl+Shift+Z arrives as keysym "Z")."""
    keysym = key.upper() if shift else key.lower()
    modifiers = ["Control"] + (["Command"] if is_mac(widget) else [])
    for modifier in modifiers:
        widget.bind(f"<{modifier}-{keysym}>", handler, add=add)


def label(widget, key, *, shift=False) -> str:
    """How a shortcut is written in menus and tooltips: ⌘S or Ctrl+S."""
    if is_mac(widget):
        return ("⇧" if shift else "") + "⌘" + key.upper()
    return "Ctrl+" + ("Shift+" if shift else "") + key.upper()


def redo_label(widget) -> str:
    """Redo is written Shift-Cmd-Z on a Mac and Ctrl+Y on the PC; both
    shortcuts work on both."""
    return label(widget, "z", shift=True) if is_mac(widget) else label(widget, "y")


def delete_label(widget) -> str:
    """Deleting the selected entries: ⌘⌫ on a Mac (whose delete key is
    Backspace), Del on the PC."""
    return "⌘⌫" if is_mac(widget) else "Del"
