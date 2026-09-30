import subprocess, os
from PIL import Image, ImageDraw, ImageFont

SOCK = "/run/user/1000/bench-tmux.sock"
OUT = "/home/user/Downloads/gmktecevox2/bench/2026-09-29-agentic-efficiency/run"
FONT = "/usr/share/fonts/TTF/JetBrainsMonoNerdFont-Regular.ttf"
SIZE = 14

font = ImageFont.truetype(FONT, SIZE)
cw = int(font.getlength("M")) + 1
lh = SIZE + 3

panes = subprocess.run(
    ["tmux", "-S", SOCK, "list-panes", "-a", "-F", "#{session_name} #{window_index} #{pane_index}"],
    capture_output=True, text=True).stdout
panes = [l.split() for l in panes.splitlines() if l.strip()]

for sess, win, pane in panes:
    text = subprocess.run(
        ["tmux", "-S", SOCK, "capture-pane", "-p", "-t", f"{sess}:{win}.{pane}"],
        capture_output=True, text=True).stdout.rstrip("\n")
    lines = text.split("\n")
    wcol = max(len(l) for l in lines) if lines else 1
    img = Image.new("RGB", (wcol * cw + 8, len(lines) * lh + 8), "black")
    d = ImageDraw.Draw(img)
    for i, l in enumerate(lines):
        d.text((4, 4 + i * lh), l, font=font, fill="white")
    path = os.path.join(OUT, f"pane_{sess}_{win}_{pane}.png")
    img.save(path)
    print(f"{path} {os.path.getsize(path)}")
