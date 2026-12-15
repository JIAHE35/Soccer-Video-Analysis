#!/bin/sh
# Run from Finder or any working directory after the one-time setup in README.md.
set -eu
cd "$(dirname "$0")"
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
if [ ! -x .venv/bin/python ] || [ ! -f web/dist/index.html ]; then
    echo "Run the one-time web setup in README.md first."
    exit 1
fi
for tool in ffmpeg ffprobe; do
    command -v "$tool" >/dev/null || { echo "Install FFmpeg with ffprobe first."; exit 1; }
done
echo "PitchInsight  http://127.0.0.1:8000   (Ctrl+C to stop)"
exec .venv/bin/python -m src.web
