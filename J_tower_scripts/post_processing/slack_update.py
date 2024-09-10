# conda activate /hlabhome/chopra.r/.conda/envs/chopravi/
import requests
import os
import time
from post_pro_utils import *
from gen_cross_objs import generate_cross_obj
from extract_cross_clips import cut_video_from_rungTouch_obj
from post_pro_utils import * # easy for debugging
import pickle

base = "/media/bs001r/watchtower_tmp"

def get_recent_files(folder_path):
    global msg
    new_files = []
    for filename in os.listdir(folder_path):
        file_path = os.path.join(folder_path, filename)
        if os.path.isfile(file_path):
            file_mod_time = os.path.getmtime(file_path)
            if 7 * 60 <= current_time - file_mod_time <= 37 * 60: # 30 minutes
                new_files.append(filename)
    return new_files

def send_slack_message():
    global msg
    # got this from https://api.slack.com/apps/A07GQSBE7GU/incoming-webhooks?
    # api.slack -> features -> incoming webhooks
    response = requests.post("https://hooks.slack.com/services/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",
            data = '{"text" : "%s"}' % msg)
    print(response.text)
    msg = ''

device_dict = {
    'cage1-ladder' : '128.252.128.145',
    'cage1-camera1' : '128.252.76.131',
    'cage1-camera2' : '128.252.76.136',
    'cage2-ladder' : '128.252.128.98',
    'cage2-camera1' : '128.252.76.106',
    'cage2-camera2' : '128.252.76.204',
    'cage3-ladder' : '128.252.76.28',
    'cage3-camera1' : '128.252.128.63',
    'cage3-camera2' : '128.252.76.16'
}

done_list = []
def main():
    global msg
    global done_list
    print(len(done_list))
    animals = ["RCC00020", "RCC00022"]
    for animal in animals:
        digi_folder = f"{base}/{animal}/touch_digital"
        for last_digital_f in get_recent_files(digi_folder):
            if last_digital_f != 1:
                if last_digital_f in done_list:
                    print(f"I have done {last_digital_f}, don't do anything")
                    continue
                else:
                    done_list.append(last_digital_f)
                print(last_digital_f)
                time.sleep(3) # make sure that the timestamp file is uploaded
                obj_fname, cross_obj = generate_cross_obj(f"{digi_folder}/{last_digital_f}", base, animal)
                valid_crosses = cross_obj['valid_crosses']
                light_on = cross_obj['light_state_activate_seconds']
                msg += f"{last_digital_f}, light activated for {light_on} seconds\n"
                for camera, side in zip(['camera1', 'camera2'], ['videos_0x5A', 'videos_0x5B']):
                    video_status = cross_obj[f"{side}_status"]
                    s = side.replace("videos_", "")
                    if video_status != "good":
                        msg += f"\n \t video on {s} is not good, status: {video_status} \n"
                    if not cross_obj[side]:
                        device = f"{animal}-{camera}"
                        msg += f"\n \t ERORR!!!!!! video on {s} is down, check: \n ssh {device}@{device_dict[device]}\n"
                msg += f"\t {len(valid_crosses)} crosses, lasted {[c['cross_duration'] for c in valid_crosses]} seconds\n"
                for device in ["touch_0x5A", "touch_0x5B", "beam_state"]:
                    msg += f"\t {device} active for {cross_obj[f'{device}_activate_seconds']} seconds \n"
                msg += "\n\n"
                cut_video_from_rungTouch_obj(obj_fname, animal)
    msg += " \n --------------------------- \n "
    print(msg)
    send_slack_message()

while True:
    sleep_mins = 30
    current_time = time.time()
    msg = f"At {time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(current_time))}, in the past {sleep_mins} mins, I have:\n"
    main()
    time.sleep(sleep_mins * 60) # wake up every 30 mins

import pickle
rungTouch_obj_file = '/media/bs001r/watchtower_tmp/cage2/cross_clips/rungTouch_cage2_2024-08-31_19-04-22_To_2024-08-31_19-34-22.pkl'
with open(rungTouch_obj_file, 'rb') as f:
    rungTouch_obj = pickle.load(f)

rungTouch_obj['valid_crosses']
