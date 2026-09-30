#!/usr/bin/env python3
"""Render each tmux pane (socket /run/user/1000/bench-tmux.sock) to a PNG."""
import os, subprocess
from PIL import Image, ImageDraw, ImageFont

SOCK = "/run/user/1000/bench-tmux.sock"
OUT = os.path.dirname(os.path.abspath(__file__))
FONT_PATH = "/usr/share/fonts/noto/NotoSansMono-Regular.ttf"
FS = 16  # font size
LH = 20  # line height
PAD = 8

font = ImageFont.truetype(FONT_PATH, FS)
# measure one cell
tmp = Image.new("RGB", (10, 10))
d = ImageDraw.Draw(tmp)
cell_w = d.textlength("M", font=font)

def render(text, path):
    lines = text.split("\n")
    w = int(max(len(l) for l in lines) * cell_w) + 2 * PAD
    h = len(lines) * LH + 2 * PAD
    img = Image.new("RGB", (w, h), (30, 30, 30))
    d = ImageDraw.Draw(img)
    for i, line in enumerate(lines):
        d.text((PAD, PAD + i * LH), line, font=font, fill=(220, 220, 220))
    img.save(path)
    return os.path.getsize(path)

panes = subprocess.check_output(
    ["tmux", "-S", SOCK, "list-panes", "-a",
     "-F", "#{session_name} #{window_index} #{pane_index} #{pane_id}"],
    text=True).strip().splitlines()

for p in panes:
    sess, win, idx, pid = p.split()
    text = subprocess.check_output(
        ["tmux", "-S", SOCK, "capture-pane", "-p", "-t", f"{sess}:{win}.{idx}"],
        text=True)
    name = f"pane_{sess}_w{win}_p{idx}.png"
    path = os.path.join(OUT, name)
    size = render(text, path)
    print(f"{path} {size}")
