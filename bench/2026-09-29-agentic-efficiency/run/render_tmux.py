import sys
import re
import os
from PIL import Image, ImageDraw, ImageFont

def parse_ansi(text):
    tokens = []
    current_color = (255, 255, 255)
    colors = {
        '31': (255, 0, 0),
        '32': (0, 255, 0),
        '33': (255, 255, 0),
        '34': (0, 0, 255),
        '35': (255, 0, 255),
        '36': (0, 255, 255),
        '37': (255, 255, 255),
    }
    ansi_pattern = re.compile(r'\x1b\[([0-9;]*)[m]')
    last_idx = 0
    for match in ansi_pattern.finditer(text):
        if match.start() > last_idx:
            tokens.append((text[last_idx:match.start()], current_color))
        code = match.group(1)
        if code == '0' or not code:
            current_color = (255, 255, 255)
        else:
            for c in code.split(';'):
                if c in colors:
                    current_color = colors[c]
        last_idx = match.end()
    if last_idx < len(text):
        tokens.append((text[last_idx:], current_color))
    return tokens

def render_pane(text, width_chars, height_chars, font_path, output_path):
    try:
        font = ImageFont.truetype(font_path, 15)
    except:
        font = ImageFont.load_default()
    
    # Use a fixed-width estimate if default font is used
    if hasattr(font, 'getbbox'):
        left, top, right, bottom = font.getbbox("m")
        char_w = right - left
        char_h = bottom - top
    else:
        char_w, char_h = 8, 15

    img = Image.new('RGB', (width_chars * char_w, height_chars * char_h), (0, 0, 0))
    draw = ImageDraw.Draw(img)
    
    lines = text.splitlines()
    y_offset = 0
    for line in lines:
        if y_offset >= height_chars * char_h:
            break
        tokens = parse_ansi(line)
        x_offset = 0
        for token_text, color in tokens:
            for char in token_text:
                if x_offset >= width_chars * char_w:
                    break
                draw.text((x_offset, y_offset), char, font=font, fill=color)
                x_offset += char_w
        y_offset += char_h
        
    img.save(output_path)

if __name__ == "__main__":
    if len(sys.argv) < 5:
        print("Usage: python3 render_tmux.py <text_file> <width> <height> <output_png>")
        sys.exit(1)
    with open(sys.argv[1], 'r', encoding='utf-8', errors='ignore') as f:
        text = f.read()
    render_pane(text, int(sys.argv[2]), int(sys.argv[3]), "/usr/share/fonts/Adwaita/AdwaitaMono-Regular.ttf", sys.argv[4])
