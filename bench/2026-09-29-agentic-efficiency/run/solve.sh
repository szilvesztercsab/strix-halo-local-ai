#!/bin/bash

SOCKET="/run/user/1000/bench-tmux.sock"
OUTPUT_DIR="pane_images"
mkdir -p "$OUTPUT_DIR"

# Get list of panes with dimensions: pane_id width height
tmux -S "$SOCKET" list-panes -a -F '#{pane_id} #{pane_width} #{pane_height}' | while read -r pid w h; do
    echo "Processing pane $pid ($w x $h)..."
    
    # Use capture-pane to save output to a temporary file. 
    # We use -p to print to stdout and redirect. 
    # We need the content with ANSI colors, which capture-pane -p provides.
    txt_file="${OUTPUT_DIR}/${pid}.txt"
    png_file="${OUTPUT_DIR}/${pid}.png"
    
    tmux -S "$SOCKET" capture-pane -p -t "$pid" > "$txt_file"
    
    # Use render_tmux.py to create the PNG
    # Usage: python3 render_tmux.py <text_file> <width> <height> <output_png>
    python3 render_tmux.py "$txt_file" "$w" "$h" "$png_file"
    
    if [ -f "$png_file" ]; then
        size=$(stat -c%s "$png_file")
        echo "$png_file $size"
    else
        echo "Failed to create $png_file"
    fi
done
