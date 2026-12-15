#!/bin/bash
# Supervisor loop for bucket_video.py. Relaunches it whenever it exits non-zero (the
# in-script watchdog hard-exiting on a camera hang, or a real crash). Never touches any
# other process on the Pi -- this is the fix for the old camera_recording.sh pattern of
# `sudo pkill python3`, which could kill unrelated python processes.
#
# Usage: ./bucket_video_watchdog.sh <animal_name>

if [ -z "$1" ]; then
    echo "Usage: $0 <animal_name>"
    exit 1
fi

cd "$(dirname "$0")"

while true; do
    python3 bucket_video.py "$1"
    exit_code=$?
    if [ $exit_code -eq 0 ]; then
        echo "bucket_video.py exited cleanly (Ctrl+C). Not restarting."
        break
    fi
    echo "bucket_video.py exited with code $exit_code, restarting in 3s..."
    sleep 3
done
