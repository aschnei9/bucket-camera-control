# conda activate hlab
import requests
import os
import time
from post_pro_utils import *
from gen_cross_objs import *
from extract_cross_clips import *
import pickle

base = "/media/bs006r"
device_dict = {
    'RCC00021-ladder' : '128.252.128.145',
    'RCC00021-camera1' : '128.252.76.131',
    'RCC00021-camera2' : '128.252.76.136',
    'RCC00022-ladder' : '128.252.128.98',
    'RCC00022-camera1' : '128.252.76.106',
    'RCC00022-camera2' : '128.252.76.204',
    'RCC00023-ladder' : '128.252.76.28',
    'RCC00023-camera1' : '128.252.128.63',
    'RCC00023-camera2' : '128.252.76.16'
}

def get_recent_files(folder_path):
    global msg
    new_files = []
    for filename in os.listdir(folder_path):
        file_path = os.path.join(folder_path, filename)
        if os.path.isfile(file_path):
            file_mod_time = os.path.getmtime(file_path)
            if 7 * 60 <= start_time - file_mod_time <= 60 * 60: # last hour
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

done_list = []
def main():
    global msg
    global done_list
    print(len(done_list))
    animals = ["RCC00020", "RCC00021", "RCC00022"]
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
                obj_fname, cross_obj = generate_cross_obj(f"{digi_folder}/{last_digital_f}", base, animal)
                valid_crosses = cross_obj['valid_crosses']
                light_on = cross_obj['light_state_activate_seconds']
                msg += f"{last_digital_f}, light activated for {light_on} seconds\n"
                for camera, side in zip(['camera1', 'camera2'], ['videos_0x5A', 'videos_0x5B']):
                    video_status = cross_obj[f"{side}_status"]
                    s = side.replace("videos_", "")
                    if video_status != "good":
                        msg += f"\n \t video on {s} is not good, status: {video_status} \n"
                    if not video_status:
                        device = f"{animal}-{camera}"
                        msg += f"\n \t ERORR!!!!!! video on {s} is down, check: \n ssh {device}@{device_dict[device]}\n"
                msg += f"\t {len(valid_crosses)} crosses, lasted {[c['cross_duration'] for c in valid_crosses]} seconds\n"
                for device in ["touch_0x5A", "touch_0x5B", "beam_state"]:
                    msg += f"\t {device} active for {cross_obj[f'{device}_activate_seconds']} seconds \n"
                msg += "\n\n"
                camera1_clips, camera2_clips = cut_video_from_rungTouch_obj(obj_fname, animal)
    msg += " \n --------------------------- \n "
    print(msg)
    send_slack_message()

sleep_mins = 20
sleep_seconds = sleep_mins * 60
while True:
    start_time = time.time()
    msg = f"At {time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(start_time))}, in the past {sleep_mins} mins, I have:\n"
    main()
    elapsed_time = time.time() - start_time
    time_to_sleep = max(0, sleep_seconds - elapsed_time)
    print(msg)
    print(f"sleeping for {time_to_sleep}s")
    time.sleep(time_to_sleep)

## individual crosses checking
import pickle
from glob import glob
rungTouch_obj_file = glob('/media/bs006r/RCC00020/rungTouch_objs/rungTouch_RCC00020_2024-09-27_14-17*.pkl')[0]
with open(rungTouch_obj_file, 'rb') as f:
    rungTouch_obj = pickle.load(f)

def print_cross(cd):
    print(f'cross start, end, duration: {cd["cross_start"]}, {cd["cross_end"]}, {cd["cross_duration"]}')
    print(f'outside touches {cd["touch_interval_0x5A"]}')
    print(f'inside touches {cd["touch_interval_0x5B"]}')

for i in range(min(5, len(rungTouch_obj['valid_crosses']))):
    print_cross(rungTouch_obj['valid_crosses'][i])
    print("---")

animal = "RCC00022"
file_base = "/media/bs006r"
rungTouch_file = f'{file_base}/{animal}/touch_digital/{animal}-ladder_startAt_2024-09-18_03-09-29_digital.csv'
