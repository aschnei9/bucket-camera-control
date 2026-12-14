#!/bin/bash

device=$HOSTNAME
cage_num=${device%%-*}
camera=${device#*-}
tmux_session="recording"
csv_suffix="_sync_timestamp.csv"
sleep_time=12
remote="jimmy.zhong@marvin.wustl.edu"
last_frame=0

if [ -f /sys/module/imx296/parameters/trigger_mode ]; then
    sudo bash -c 'echo 1 > /sys/module/imx296/parameters/trigger_mode'
fi
# Array to keep track of background PIDs
PIDS=()

cleanup() {
    for pid in "${PIDS[@]}"; do
        sudo kill "$pid" 2>/dev/null
    done
    tmux kill-session -t $tmux_session
    sudo pkill python3
    libcamera-vid -t 300 >/dev/null # refresh the camera
}

ctrl_c_exit() {
    echo "Interrupt received. Closing tmux session and terminating background processes..."
    cleanup
    exit 1
}

wait_or_upload() {
    old_csv=$(find . -name "$csv_f" -type f -not -newermt "$(date -d '12 seconds ago' '+%Y-%m-%d %H:%M:
%S')")
    if [ -z "$old_csv" ]; then
        return 0 # don't do anything, wait
    fi
    for csv_file in $old_csv; do
        if grep -q "$csv_file" $issued_upload; then
            continue # tried uploaded before, don't do that again
        fi
        vid_file=$(echo $csv_file | sed "s/$csv_suffix$/.h264/") # that extra $ matches the end of the file
        # use && to ensure only remove when it was succesfully uploaded
        echo "uploading $csv_file and $vid_file"
        scp $csv_file ${remote}:${ts_upload}
        echo $csv_file >> $issued_upload
        if [ $? -eq 0 ]; then
            rm -f $csv_file
        else
            echo $csv_file >> $failed_upload
            echo "SCP failed to upload $csv_file to $ts_upload, skip remove"
        fi
        sleep $sleep_time
        scp $vid_file ${remote}:${vid_upload}
        if [ $? -eq 0 ]; then
            rm -f $vid_file
        else
            echo "SCP failed to upload $vid_file to $vid_upload, skip remove"
        fi
    done
}

start_recording() {
    tmux new-session -d -s $tmux_session "nice -n 10 ionice -c 2 -n 4 python3 Desktop/J_tower_scripts/frame_trigger_continuous_video.py $animal_name $last_frame"
}

restart_recording() {
    echo "Restarting recording..."
    cleanup
    start_recording
    sleep $sleep_time
}

exp_usage="./Deskop/J_tower_scripts/camera_recording.sh /media/bs006r RCC00027"

if [ -z "$1" ]; then
    echo "Error: please tell me to save my videos. E.g. /media/bs006r"
    exit 1
elif [ -z "$2" ]; then
    echo "Error: please tell me which animal are you recording. E.g. RCC00021"
    exit 1
else
    upload_loc="$1"
    animal_name="$2"
    upload_root="${upload_loc}/${animal_name}"
    ts_upload="${upload_root}/${camera}_video_timestamps"
    vid_upload="${upload_root}/${camera}_videos"
    csv_f=${animal_name}-${camera}*${csv_suffix}
    camera_f=${animal_name}-${camera}*.h264
    echo "Doing: ${animal_name}:"
    echo "CSV search string: ${csv_f}"
    echo "upload to: ${ts_upload} ,"
    echo "and ${vid_upload}"
    ssh "$remote" "mkdir -p $ts_upload"
    ssh "$remote" "mkdir -p $vid_upload"
fi

if [[ -f $camera_f ]]; then
    rm -f $camera_f
    rm -f $csv_f
fi

# Set up a trap to catch the SIGINT (Ctrl+C) signal
trap ctrl_c_exit SIGINT
failed_upload="failed_upload_$(date '+%Y-%m-%d_%H-%M-%S').txt"
issued_upload="issued_upload_$(date '+%Y-%m-%d_%H-%M-%S').txt"
echo "failed:" > $failed_upload
echo "issued:" > $issued_upload
start_recording

while true; do
    sleep $sleep_time
    latest_csv=$(ls -t $csv_f | head -n 1)
    if [[ -z "$latest_csv" ]]; then
        sleep 6
        if [[ -z "$latest_csv" ]]; then # prevent the scenario where the file is uploaded, but the new file has not been written (there is a 5s delay in write)
            echo "No CSV files found!"
            restart_recording
        fi
    else
        last_frame=$( tail -n 1 $csv_f | awk -F ',' '{print $3}' )
        wait_or_upload &
        PIDS+=($!)
    fi
done

