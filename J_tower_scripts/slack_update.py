# conda activate /hlabhome/chopra.r/.conda/envs/chopravi/
import requests
import os
import time
from post_processing_utils import *
from post_gen_cross_objs import generate_cross_obj
from post_extract_cross_clips import cut_video_from_rungTouch_obj

base = "/media/bs001r/watchtower_tmp"
done_list = []

def get_recent_files(folder_path):
    global msg
    new_files = []
    for filename in os.listdir(folder_path):
        file_path = os.path.join(folder_path, filename)
        if os.path.isfile(file_path):
            file_mod_time = os.path.getmtime(file_path)
            if current_time - file_mod_time <= 30 * 60: # 30 minutes
                new_files.append(filename)
    if len(new_files) == 1:
        return new_files[0]
    else:
        msg += f"At {folder_path} I expect 1 digital csv file, but I got {new_files} \n"
        return 1 # error status

def send_slack_message():
    global msg
    # got this from https://api.slack.com/apps/A07GQSBE7GU/incoming-webhooks?
    # api.slack -> features -> incoming webhooks
    response = requests.post("https://hooks.slack.com/services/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",
            data = '{"text" : "%s"}' % msg)
    print(response.text)
    msg = ''

def main():
    global msg
    global done_list
    print(len(done_list))
    cages = ["cage1","cage2","cage3"]
    for cage in cages:
        digi_folder = f"{base}/{cage}/touch_digital"
        last_digital_f = get_recent_files(digi_folder)
        if last_digital_f != 1:
            if last_digital_f in done_list:
                print(f"I have done {last_digital_f}, don't do anything")
                continue
            else:
                done_list.append(last_digital_f)
            print(last_digital_f)
            time.sleep(3) # make sure that the timestamp file is uploaded
            obj_fname, cross_obj = generate_cross_obj(f"{digi_folder}/{last_digital_f}", cage)
            valid_crosses = cross_obj['valid_crosses']
            light_on = cross_obj['light_state_activate_seconds']
            msg += f"{last_digital_f}, light activated for {light_on} seconds\n"
            for var in ['video_0x5A_exist', 'video_0x5B_exist']:
                side = var.replace("_exist", "")
                video = cross_obj[var]
                if video == "sync_broken":
                    msg += f"\t video on {side}: {video.split('/')[-1]} \n"
                if not video:
                    camera = "camera1" if side == "video_0x5B" else "camera2"
                    msg += f"\n ERORR!!!!!! video on {side} is down, go check {cage}-{camera} \n"
            msg += f"\t {len(valid_crosses)} crosses, lasted {[c['cross_duration'] for c in valid_crosses]} seconds\n"
            for device in ["touch_0x5A", "touch_0x5B", "beam_state"]:
                msg += f"\t {device} active for {cross_obj[f'{device}_activate_seconds']} seconds \n"
            msg += "\n\n"
            cut_video_from_rungTouch_obj(obj_fname, cage)
    msg += " \n --------------------------- \n "
    print(msg)
    send_slack_message()

while True:
    current_time = time.time()
    msg = f"At {time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(current_time))}, in the past 30 mins, I have:\n"
    main()
    time.sleep(30 * 60 + 10) # wake up every 30 mins


from post_processing_utils import *
from post_gen_cross_objs import generate_cross_obj
from post_extract_cross_clips import cut_video_from_rungTouch_obj
import pickle
cages = ["cage1","cage2","cage3"]
for cage in cages:
    digi_files = glob.glob(f"/media/bs001r/watchtower_tmp/{cage}/touch_digital/*.csv")
    digi_files.sort()
    for f in digi_files:
        print(f, cage)
        obj_fname, cross_obj = generate_cross_obj(f, cage)
        cut_video_from_rungTouch_obj(obj_fname, cage)
