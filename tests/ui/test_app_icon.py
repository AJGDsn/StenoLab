"""
Tests for StenoLab's own icon: the files made by assets/build_icons.py from
assets/stenolab.svg, and which one the window uses.
"""
import importlib.util
import os
import struct
import tkinter as tk
from types import SimpleNamespace

import pytest

import main
from ui import shortcuts

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ASSETS = os.path.join(ROOT, "assets")


def png_size(path):
    with open(path, "rb") as f:
        head = f.read(24)
    assert head[:8] == b"\x89PNG\r\n\x1a\n", path
    return struct.unpack(">II", head[16:24])


@pytest.mark.parametrize("path, size", [
    ("assets/stenolab.png", 256),
    ("assets/stenolab-mac.png", 512),
    ("web/icon-180.png", 180),
    ("web/icon-192.png", 192),
    ("web/icon-512.png", 512),
])
def test_each_icon_picture_is_square_at_its_size(path, size):
    assert png_size(os.path.join(ROOT, path)) == (size, size)


def test_the_pc_icon_file_holds_small_and_large_frames():
    with open(os.path.join(ASSETS, "stenolab.ico"), "rb") as f:
        reserved, kind, count = struct.unpack("<HHH", f.read(6))
        sizes = {(f.read(16)[0] or 256) for _ in range(count)}
    assert (reserved, kind) == (0, 1)
    assert {16, 32, 48, 256} <= sizes


def test_the_mac_launcher_icon_is_an_icns_file():
    with open(os.path.join(ASSETS, "stenolab.icns"), "rb") as f:
        assert f.read(4) == b"icns"


def test_the_pc_and_ipad_versions_drop_the_shadow_and_fill_the_square():
    pytest.importorskip("PIL")
    spec = importlib.util.spec_from_file_location(
        "build_icons", os.path.join(ASSETS, "build_icons.py"))
    build = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(build)
    with open(build.SOURCE, encoding="utf-8") as f:
        svg = f.read()
    assert build.TILE in svg and 'id="shadow"' in svg
    square = build.variant(svg, 0, 1024, 0)
    assert 'id="shadow"' not in square and build.TILE not in square
    assert 'x="0" y="0" width="1024" height="1024" rx="0"' in square
    assert 'transform="translate(-124.272 -124.272) scale(1.24272)"' in square


@pytest.mark.parametrize("mac, picture", [(True, "stenolab-mac.png"),
                                          (False, "stenolab.png")])
def test_the_window_uses_the_mac_version_on_a_mac(monkeypatch, mac, picture):
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("Tk is not available")
    try:
        root.withdraw()
        monkeypatch.setattr(shortcuts, "is_mac", lambda widget: mac)
        loaded = []
        monkeypatch.setattr(main.tk, "PhotoImage",
                            lambda file: loaded.append(os.path.basename(file)) or "img")
        window = SimpleNamespace(tk=root.tk, iconphoto=lambda *a: None,
                                 iconbitmap=lambda *a: None)
        main.StenoApp._apply_window_icon(window)
        assert loaded == [picture]
    finally:
        root.destroy()
