# conda activate /hlabhome/chopra.r/.conda/envs/chopravi/
import requests
import os
import time
from post_pro_utils import *
from gen_cross_objs import *
from extract_cross_clips import *

NCPU = '1'
os.environ['OPENBLAS_NUM_THREADS'] = NCPU
os.environ['NUM_WORKERS'] = NCPU
os.environ['MKL_NUM_THREADS'] = NCPU
os.environ['NUMEXPR_NUM_THREADS'] = NCPU
os.environ['OMP_NUM_THREADS'] = NCPU

base = "/media/bs007r"
cage1_animal = "RCC00115"
cage2_animal = "RCC00116"
cage3_animal = "RCC00117"
cage4_animal = "RCC00118"
cage5_animal = "empty"
cage6_animal = "empty"

animals = [cage1_animal, cage2_animal, cage6_animal, cage3_animal, cage4_animal]
animals = [a for a in animals if a != "empty"]
ephys_animals = {x:{} for x in animals if "Ladder" in x}

for animal in ephys_animals:
    ephys_loc = input(f"Enter the full path for the ecube recording for {animal}: ") # /media/bs006r/RCC47_52_53_record/RCC00052_L4_W2_2025-07-21_09-19-20
    ephys_sync_channel = input(f"Enter the ephys sync pulse port for {animal}: ")
    ephys_animals[animal]["ephys_loc"] = ephys_loc.strip()
    ephys_animals[animal]["ephys_sync_channel"] = int(ephys_sync_channel)

device_dict = {
    f'{cage1_animal}-ladder' : 'cage1-ladder@10.225.179.164', # cage1
    f'{cage1_animal}-camera1' : 'cage1-camera1@10.225.179.66',
    f'{cage1_animal}-camera2' : 'cage1-camera2@10.225.179.169',
    f'{cage2_animal}-ladder' : 'cage2-ladder@10.225.179.132', # cage2
    f'{cage2_animal}-camera1' : 'cage2-camera1@10.225.179.133',
    f'{cage2_animal}-camera2' : 'cage2-camera2@10.225.179.100',
    f'{cage3_animal}-ladder' : 'cage3-ladder@10.225.179.135', # cage3
    f'{cage3_animal}-camera1' : 'cage3-camera1@10.225.179.193',
    f'{cage3_animal}-camera2' : 'cage3-camera2@10.225.179.69',
    f'{cage4_animal}-ladder' : 'cage4-ladder@10.225.179.128', # cage4
    f'{cage4_animal}-camera1' : 'cage4-camera1@10.225.179.154',
    f'{cage4_animal}-camera2' : 'cage4-camera2@10.225.179.139',
    f'{cage5_animal}-ladder' : 'cage5-ladder@10.225.179.221', # cage5
    f'{cage5_animal}-camera1' : 'cage5-camera1@10.225.179.126',
    f'{cage5_animal}-camera2' : 'cage5-camera2@10.225.179.44',
    f'{cage6_animal}-ladder' : 'cage6-ladder@10.225.179.203', # cage6
    f'{cage6_animal}-camera1' : 'cage6-camera1@10.225.179.184',
    f'{cage6_animal}-camera2' : 'cage6-camera2@10.225.179.97',
}

def get_recent_files(folder_path):
    global msg
    new_files = []
    for filename in os.listdir(folder_path):
        file_path = os.path.join(folder_path, filename)
        if os.path.isfile(file_path):
            file_mod_time = os.path.getmtime(file_path)
            if 8 * 60 <= start_time - file_mod_time <= 1.5 * 60 * 60: # last hour
                new_files.append(filename)
    new_files = np.sort(new_files)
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
                if animal in ephys_animals:
                    print("doing ephys alignment")
                    obj_fname, cross_obj = generate_cross_obj(f"{digi_folder}/{last_digital_f}", base, animal,
                                                              ephys_animals[animal]["ephys_loc"],
                                                              ephys_animals[animal]["ephys_sync_channel"])
                else:
                    obj_fname, cross_obj = generate_cross_obj(f"{digi_folder}/{last_digital_f}", base, animal)
                valid_crosses = cross_obj['valid_crosses']
                light_on = cross_obj['light_state_activate_seconds']
                msg += f"{last_digital_f}, light activated for {light_on} seconds\n"
                for camera, side in zip(['camera1', 'camera2'], ['videos_0x5B', 'videos_0x5A']):
                    video_status = cross_obj[f"{side}_status"]
                    if not video_status:
                        device = f"{animal}-{camera}"
                        msg += f"\n \t ERORR!!!!!! {side} is down, check: \n ssh {device_dict[device]}\n"
                    else:
                        if video_status == "good":
                            exp_frame, real_frame = cross_obj[f"{side}_expected_frames"], cross_obj[f"{side}_record_frames"]
                            msg += f"For {side}, I expect {exp_frame}, got {real_frame}, missing {exp_frame - real_frame} frames\n"
                        else:
                            msg += f"\n \t {side} is not good, status: {video_status} \n"
                msg += f"\t {len(valid_crosses)} crosses, lasted {[c['cross_duration'] for c in valid_crosses]} seconds\n"
                for device in ["touch_0x5A", "touch_0x5B", "beam_state"]:
                    msg += f"\t {device} active for {cross_obj[f'{device}_activate_seconds']} seconds \n"
                msg += "\n\n"
                camera1_clips, camera2_clips = cut_video_from_rungTouch_obj(obj_fname, base, animal)
    msg += " \n --------------------------- \n "
    print(msg)
    send_slack_message()

sleep_mins = 20
sleep_seconds = sleep_mins * 60
while True:
    start_time = time.time()
    msg = f"At {time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(start_time))}, in the past {sleep_mins} mins, I have:\n"
    main() # doing all the work!!!
    elapsed_time = time.time() - start_time
    time_to_sleep = max(0, sleep_seconds - elapsed_time)
    print(msg)
    print(f"sleeping for {time_to_sleep}s")
    time.sleep(time_to_sleep)

