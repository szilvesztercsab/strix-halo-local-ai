import subprocess
import sys
import os
from PIL import Image, ImageDraw, ImageFont

def capture_pane(pane_id, width, height, output_file, socket_path):
    try:
        # tmux capture-pane -p -t <pane_id> -S -<height>
        cmd = ["tmux", "-S", socket_path, "capture-pane", "-p", "-t", pane_id, f"-S -{height}"]
        result = subprocess.run(cmd, capture_output=True, text=True, check=True)
        lines = result.stdout.splitlines()
    except subprocess.CalledProcessError as e:
        print(f"Error capturing pane {pane_id}: {e}")
        return False

    # Ensure we have exactly height lines
    while len(lines) < height:
        lines.append("")
    if len(lines) > height:
        lines = lines[:height]

    # Load font
    font = None
    font_paths = [
        "/usr/share/fonts/truetype/dejavu/DejaVuMono.ttf",
        "/usr/share/fonts/FreeMono.ttf",
        "/usr/share/fonts/TTF/DejaVuMono.ttf",
        "/usr/share/fonts/freefont/FreeMono.ttf"
    ]
    for path in font_paths:
        if os.path.exists(path):
            font = ImageFont.truetype(path, 14)
            break
    if font is None:
        font = ImageFont.load_default()

    # Determine character dimensions
    # Use a sample character to estimate size
    sample_text = "A"
    bbox = draw_test_bbox(sample_text, font)
    char_w = bbox[2] - bbox[0]
    char_h = bbox[3] - bbox[1]
    # Add some padding for better look
    char_w += 1
    char_h += 1

    img_width = width * char_w
    img_height = height * char_h
    
    image = Image.new('RGB', (img_width, img_height), color=(0, 0, 0))
    draw = ImageDraw.Draw(image)

    y = 0
    for line in lines:
        # Truncate line if it's longer than width
        line_text = line[:width]
        # If line is shorter than width, it will just draw up to its end
        draw.text((0, y), line_text, fill=(255, 255, 255), font=font)
        y += char_h

    image.save(output_file)
    return True

def draw_test_bbox(text, font):
    # Create a dummy image to get bbox
    img = Image.new('RGB', (100, 100))
    draw = ImageDraw.Draw(img)
    bbox = draw.textbbox((0, 0), text, font=font)
    return bbox

if __name__ == "__main__":
    if len(sys.argv) != 6:
        print("Usage: capture_panes.py <socket_path> <pane_id> <width> <height> <output_file>")
        sys.exit(1)

    socket_path, pane_id, width, height, output_file = sys.argv[1:]
    if capture_pane(pane_id, int(width), int(height), output_file, socket_path):
        print(f"SUCCESS:{output_file}")
    else:
        print("FAILURE")
