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


def menu_label(widget, key, *, shift=False) -> str:
    """A shortcut as a menu's accelerator.  A Mac's native menus read
    "Command-S" and draw it as ⌘S themselves; given "⌘S" they show it wrong."""
    if is_mac(widget):
        return ("Shift-" if shift else "") + "Command-" + key.upper()
    return label(widget, key, shift=shift)


def redo_label(widget, *, menu=False) -> str:
    """Redo is written Shift-Cmd-Z on a Mac and Ctrl+Y on the PC; both
    shortcuts work on both."""
    write = menu_label if menu else label
    return write(widget, "z", shift=True) if is_mac(widget) else write(widget, "y")


def delete_label(widget, *, menu=False) -> str:
    """Deleting the selected entries: ⌘⌫ on a Mac (whose delete key is
    Backspace), Del on the PC."""
    if not is_mac(widget):
        return "Del"
    return "Command-Backspace" if menu else "⌘⌫"
