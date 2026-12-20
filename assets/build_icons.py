"""Make every StenoLab icon file from assets/stenolab.svg.

Run it on a Mac after changing the drawing:  python3 assets/build_icons.py

The drawing is the Mac version, on the Mac's icon grid: a tile with a margin
and a soft shadow, as the Dock and Finder expect.  The PC version drops the
shadow and fills the square, as Windows icons do; the iPad viewer's icons are
plain full squares, because iPadOS rounds the corners itself.

Writes:
  assets/stenolab-mac.png   512 px, the Dock icon while StenoLab runs on a Mac
  assets/stenolab.icns      the Mac launcher's icon, 16-1024 px
  assets/stenolab.png       256 px, the window icon on the PC
  assets/stenolab.ico       16-256 px, the PC's taskbar and title bar
  web/icon-180.png, icon-192.png, icon-512.png   the iPad viewer

Needs Tk 8.7 or later (it draws SVG) and Pillow; iconutil comes with macOS.
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
import tkinter as tk

from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SOURCE = os.path.join(HERE, "stenolab.svg")
TILE = 'x="100" y="100" width="824" height="824" rx="188"'


def variant(svg, left, size, radius):
    """The drawing with its tile at (left, left, size, size), no shadow."""
    svg = re.sub(r'\s*<g id="shadow".*?</g>', "", svg, flags=re.S)
    svg = svg.replace(TILE, f'x="{left}" y="{left}" width="{size}" '
                            f'height="{size}" rx="{radius}"')
    scale = size / 824
    shift = left - 100 * scale
    return svg.replace('<g id="art">',
                       f'<g id="art" transform="translate({shift:.3f} {shift:.3f}) '
                       f'scale({scale:.5f})">')


def render(root, svg):
    """The drawing as a 1024 px Pillow image."""
    photo = tk.PhotoImage(master=root, data=svg, format="svg -scale 1")
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "icon.png")
        photo.write(path, format="png")
        return Image.open(path).convert("RGBA")


def sized(image, px):
    return image.resize((px, px), Image.LANCZOS)


def main():
    with open(SOURCE, encoding="utf-8") as f:
        svg = f.read()
    assert TILE in svg, "the tile in stenolab.svg has moved; update TILE"
    root = tk.Tk()
    root.withdraw()
    mac = render(root, svg)
    pc = render(root, variant(svg, 16, 992, 200))
    square = render(root, variant(svg, 0, 1024, 0))
    root.destroy()

    sized(mac, 512).save(os.path.join(HERE, "stenolab-mac.png"))
    sized(pc, 256).save(os.path.join(HERE, "stenolab.png"))
    pc.save(os.path.join(HERE, "stenolab.ico"),
            sizes=[(s, s) for s in (16, 20, 24, 32, 40, 48, 64, 128, 256)])
    for px in (180, 192, 512):
        sized(square, px).convert("RGB").save(
            os.path.join(ROOT, "web", f"icon-{px}.png"))

    if shutil.which("iconutil"):
        with tempfile.TemporaryDirectory() as tmp:
            iconset = os.path.join(tmp, "stenolab.iconset")
            os.mkdir(iconset)
            for pt in (16, 32, 128, 256, 512):
                sized(mac, pt).save(os.path.join(iconset, f"icon_{pt}x{pt}.png"))
                sized(mac, pt * 2).save(
                    os.path.join(iconset, f"icon_{pt}x{pt}@2x.png"))
            subprocess.run(["iconutil", "-c", "icns", iconset, "-o",
                            os.path.join(HERE, "stenolab.icns")], check=True)
    else:
        print("iconutil not found (it comes with macOS); stenolab.icns not made",
              file=sys.stderr)


if __name__ == "__main__":
    main()
