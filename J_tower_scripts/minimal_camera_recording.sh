#!/bin/bash

tmux_session="recording"
sleep_time=12
remote="wg-mjames@marvin.wustl.edu" # pd hengencamera

# sudo apt-get install tmux

# ssh-keygen -t rsa -b 2048
# ssh-copy-id wg-mjames@marvin.wustl.edu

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
    old_vid=$(find . -name "$camera_f" -type f -not -newermt "$(date -d '12 seconds ago' '+%Y-%m-%d %H:%M:
%S')")
    if [ -z "$old_vid" ]; then
        return 0 # don't do anything, wait
    fi
    for vid_file in $old_vid; do
        if grep -q "$vid_file" $issued_upload; then
            continue # tried uploaded before, don't do that again
        fi
        # use && to ensure only remove when it was succesfully uploaded
        echo "uploading $vid_file"
        echo $vid_file >> $issued_upload
        scp $vid_file ${remote}:${vid_upload}
        if [ $? -eq 0 ]; then
            rm -f $vid_file
        else
            echo $vid_file >> $failed_upload
            echo "SCP failed to upload $vid_file to $vid_upload, skip remove"
        fi
    done
}

start_recording() {
    tmux new-session -d -s $tmux_session "nice -n 10 ionice -c 2 -n 4 python3 minimal_video.py $camera"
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
else
    upload_loc="$1"
    camera="$2"
    vid_upload="${upload_loc}/James_${camera}_videos"
    camera_f=${camera}*.h264
    echo "Doing: ${camera}:"
    echo "upload to: ${vid_upload}"
    ssh "$remote" "mkdir -p $vid_upload"
fi

if [[ -f $camera_f ]]; then
    rm -f $camera_f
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
    latest_vid=$(ls -t $camera_f | head -n 1)
    if [[ -z "$latest_vid" ]]; then
        sleep 6
        if [[ -z "$latest_vid" ]]; then # prevent the scenario where the file is uploaded, but the new file has not been written (there is a 5s delay in write)
            echo "No video files found!"
            restart_recording
        fi
    else
        wait_or_upload &
        PIDS+=($!)
    fi
done

