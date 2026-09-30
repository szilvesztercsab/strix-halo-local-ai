#!/bin/bash

SOCKET="/run/user/1000/bench-tmux.sock"
OUTPUT_DIR="pane_images"
mkdir -p "$OUTPUT_DIR"

# Get list of panes and extract session:window.pane
# Output of list-panes -a is something like:
# probe-rig:1.1: [127x50] ...
# probe-rig:1.2: [72x50] ...
panes=$(tmux -S "$SOCKET" list-panes -a | cut -d':' -f1,2)

for pane in $panes; do
    echo "Processing pane: $pane"
    txt_file="${OUTPUT_DIR}/${pane//:/_}.txt"
    png_file="${OUTPUT_DIR}/${pane//:/_}.png"
    
    # Capture pane text
    tmux -S "$SOCKET" capture-pane -p -t "$pane" > "$txt_file"
    
    # Convert to PNG
    # Using Adwaita-Mono for a monospaced look
    convert -background black -fill white -font "Adwaita-Mono" -pointsize 12 caption:@"$txt_file" "$png_file"
    
    if [ -f "$png_file" ]; then
        size=$(stat -c%s "$png_file")
        echo "Created: $png_file ($size bytes)"
    else
        echo "Failed to create image for $pane"
    fi
done
