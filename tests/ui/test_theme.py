"""Tests for the colour palettes."""
from ui.theme import DARK, LIGHT


def _luminance(colour):
    """Relative luminance of a #rrggbb colour (WCAG 2)."""
    channels = [int(colour[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    channels = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    red, green, blue = channels
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def _contrast(a, b):
    light, dark = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (light + 0.05) / (dark + 0.05)


def test_the_light_tables_stripes_stand_out_as_much_as_the_dark_ones():
    # The light stripe was #f7f9fb on white: drawn, but too faint to see.
    # #eff2f6 (contrast 1.12) was still invisible on the owner's Mac screen.
    dark = _contrast(DARK["bg_panel"], DARK["bg_alt"])
    light = _contrast(LIGHT["bg_panel"], LIGHT["bg_alt"])
    assert light >= dark, f"light stripes {light:.3f} vs dark {dark:.3f}"
    assert light >= 1.2, f"light stripes {light:.3f} are too faint to see"
