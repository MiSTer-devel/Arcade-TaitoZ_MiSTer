#!/bin/sh
# video_view.sh [--no-open]: show the board's video in a browser on this Mac.
# VIDEO_SIZE=1920x1080 starts it for a scaler that sends 1080p (default 1280x720; the page can switch too).
#
# Starts util/video_view.py on bench-pc, where the capture card is, and forwards its port here, all through
# Rex. Leave it running: Ctrl-C closes the forward and stops the server. The page is
# http://localhost:8765. VIDEO_HOST=local uses a capture card on this Mac instead. Run it from Terminal, which
# can ask for the camera; VIDEO_DEVICE=1 is the second camera. Close VLC on bench-pc first, only one program can use the capture card.
set -e
HOST=${VIDEO_HOST:-wickerwaka@bench-pc}
PORT=${VIDEO_PORT:-8765}
SIZE=${VIDEO_SIZE:-1280x720}
DIR=sci_ramtest
REX=${REX:-/Applications/Rex.app/Contents/Helpers/Rex Server.rex/Contents/MacOS/rex}
HERE=$(cd "$(dirname "$0")" && pwd)

IDEAL=$(mktemp -d)/video_tune_ideal.png
if command -v uv >/dev/null; then uv run --quiet --no-project --with pillow --with numpy python "$HERE/video_tune_ideal.py" "$IDEAL"
else python3 "$HERE/video_tune_ideal.py" "$IDEAL"; fi
if [ "$HOST" = local ]; then
    [ "$1" = "--no-open" ] || (sleep 4; open "http://localhost:$PORT") &
    exec uv run --no-project --with opencv-python-headless --with numpy python "$HERE/video_view.py" \
        --port "$PORT" --size "$SIZE" --device "${VIDEO_DEVICE:-0}" --ideal "$IDEAL"
fi
"$REX" cp "$HERE/video_view.py" "$IDEAL" "$HOST:$DIR/" >/dev/null

stop() { "$REX" -S "$HOST" run -s sci-bench --focus=false --label video-view-stop --wait -- sh -c "pkill -f '[v]ideo_view.py' ; true" >/dev/null 2>&1 || true; }
stop
"$REX" -S "$HOST" run -s sci-bench --focus=false --label video-view -c "/home/${HOST%%@*}/$DIR" -- .venv/bin/python video_view.py --port "$PORT" --size "$SIZE" >/dev/null
trap 'stop' EXIT INT TERM
echo "Board video: http://localhost:$PORT  (Ctrl-C to stop)"
if [ "$1" = "--no-open" ]; then "$REX" -S "$HOST" forward new -s sci-bench -L "$PORT:localhost:$PORT"
else (sleep 1; open "http://localhost:$PORT") & "$REX" -S "$HOST" forward new -s sci-bench -L "$PORT:localhost:$PORT"; fi
