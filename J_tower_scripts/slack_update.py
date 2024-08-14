import sys
import requests
import os
import time
from post_processing_utils import *
from post_gen_cross_objs import generate_cross_obj

base = "/media/bs001r/watchtower_tmp"
current_time = time.time()
msg = f"At {time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(current_time))}, in the past hour, I have:\n"

def get_recent_files(folder_path):
    global msg
    min_time_interval = 10 * 60  # 10 minutes, wait for the video upload to complete
    max_time_interval = 30 * 60  # 30 minutes
    files_in_time_range = []
    for filename in os.listdir(folder_path):
        file_path = os.path.join(folder_path, filename)
        if os.path.isfile(file_path):
            file_mod_time = os.path.getmtime(file_path)
            if min_time_interval <= (current_time - file_mod_time) <= max_time_interval:
                files_in_time_range.append(filename)
    if len(files_in_time_range) == 1:
        return files_in_time_range[0]
    else:
        msg += f"At {folder_path}\nI expect 1 digital csv file, but I have {files_in_time_range}"
        return 1 # error status

def send_slack_message(msg):
    payload = '{"text" : "This is for Jimmy testing (using this dead channel): %s"}' % msg
    response = requests.post("https://hooks.slack.com/services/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",
            data = payload)
    print(response.text)

def main():
    global msg
    cages = ["cage1","cage2","cage3"]
    for cage in cages:
        digi_folder = f"{base}/{cage}/touch_digital"
        last_digital_f = get_recent_files(digi_folder)
        print(last_digital_f)
        if last_digital_f != 1:
            cross_obj = generate_cross_obj(f"{digi_folder}/{last_digital_f}", cage)
            valid_crosses = cross_obj['valid_crosses']
            msg += last_digital_f
            msg += f"\t video on 0x5B side (camera1) : {cross_obj['video_0x5B_exist'].split('/')[-1]} \n"
            msg += f"\t video on 0x5A side (camera2) : {cross_obj['video_0x5A_exist'].split('/')[-1]} \n"
            msg += f"\t {len(valid_crosses)} croses. Durations were: {[c['cross_duration'] for c in valid_crosses]} \n"
            for device in ["touch_0x5A", "touch_0x5B", "beam_state", "light_state", "sync_signal"]:
                msg += f"\t {device} was activated for {cross_obj[f'{device}_activate_seconds']} seconds"
    print(msg)
    send_slack_message(msg)

main()