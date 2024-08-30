#!/bin/bash

device=$HOSTNAME
cage_num=${device%%-*}
camera=${device#*-}
tmux_session="recording"
csv_suffix="_sync_timestamp.csv"
upload_root="jimmy.zhong@marvin.wustl.edu:/media/bs001r/watchtower_tmp/${cage_num}"
csv_f=${device}*${csv_suffix}
sleep_time=12

restart_recording() {
    echo "Restarting recording..."
    tmux kill-session -t $tmux_session
    pkill python3
    last_frame=$( tail -n 1 $csv_f | awk -F ',' '{print $3}' )
    {
    scp $csv_f ${upload_root}/${camera}_video_timestamps && rm $csv_f
    scp ${device}*.h264 ${upload_root}/${camera}_videos && rm ${device}*.h264
    } &
    libcamera-vid -t 500 # refresh the camera
    tmux new-session -d -s $tmux_session "python3 Desktop/J_tower_scripts/continuous_video.py $last_frame"
    sleep $sleep_time
}

if [[ -z cage*camera*.h264 ]]; then
    rm cage*camera*.h264
    rm cage*camera*.csv
fi

tmux new-session -d -s $tmux_session "python3 Desktop/J_tower_scripts/continuous_video.py 0"

memory_log=$(date "+%Y-%m-%d_%H-%M-%S")_memory_log.txt
echo memory_usage: > $memory_log

while true; do
    sleep $sleep_time
    latest_csv=$(ls -t $csv_f | head -n 1)
    free -m | awk 'NR==2{printf "Memory Usage: %s/%sMB (%.2f%%)\n", $3, $2, $3*100/$2 }' >> $memory_log
    if [[ -z "$latest_csv" ]]; then
        echo "No CSV files found!"
        restart_recording
    else
        last_modified=$(stat -c %Y "$latest_csv")
        current_time=$(date +%s)
        if (( current_time - last_modified > $sleep_time )); then
            echo "File $latest_csv not modified in the last ${sleep_time} second."
            restart_recording
        fi
    fi
done

