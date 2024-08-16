#!/bin/bash

RECORD_DURATION=900
# The first timeout is a little longer
timeout=$((2 * RECORD_DURATION + 20))
device=$HOSTNAME
cage_num=${device%%-*}
upload_root="jimmy.zhong@marvin.wustl.edu:/media/bs001r/watchtower_tmp/${cage_num}"

while true; do
    sleep 1
    timeout $timeout python3 ~/Desktop/J_tower_scripts/record_video.py $RECORD_DURATION
    if [ $? -eq 124 ]; then
        echo "Video recording was forcibly terminated after $timeout seconds."
    else
        echo "Video recording completed within the time limit: $timeout."
    fi
    {
    scp *_sync_timestamp.csv ${upload_root}/video_timestamps/. && rm *_sync_timestamp.csv
    scp *.h264 ${upload_root}/videos && rm *.h264
    } &
    timeout=$(( RECORD_DURATION + 20))
done
