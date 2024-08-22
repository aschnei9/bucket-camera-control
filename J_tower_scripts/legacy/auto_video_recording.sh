#!/bin/bash

RECORD_DURATION=900
BUFFER=10
# The first timeout is a little longer
timeout=$(( RECORD_DURATION + BUFFER))
device=$HOSTNAME
cage_num=${device%%-*}
upload_root="jimmy.zhong@marvin.wustl.edu:/media/bs001r/watchtower_tmp/${cage_num}"

while true; do
    filename_base=$(python3 ~/Desktop/J_tower_scripts/camera_wait_start.py)
    echo "$filename_base started recording"
    timeout $timeout python3 ~/Desktop/J_tower_scripts/record_video.py $RECORD_DURATION $filename_base >> log.txt
    ts_file=${filename_base}_sync_timestamp.csv
    vid_file=${filename_base}.h264
    if [ $? -eq 124 ]; then
        line_count=$(wc -l < "$ts_file")
        seconds_passed=$((line_count / 60))
        echo "$vid_file forcibly terminated after $timeout seconds. $line_count frames => $seconds_passed seconds was recorded"
    else
        echo "$vid_file finished successfully!!!"
    fi
    {
    scp $ts_file ${upload_root}/video_timestamps && rm $ts_file
    scp $vid_file ${upload_root}/videos && rm $vid_file
    } &
done

