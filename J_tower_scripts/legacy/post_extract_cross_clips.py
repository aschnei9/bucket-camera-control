# conda activate /hlabhome/chopra.r/.conda/envs/chopravi/

import cv2
import os
import pickle
from legacy.post_processing_utils import *

root, video_path, video_ts_path, ladder_csv_prefix, cage = None, None, None, None, None # needs to know which cage
def initialized_variables(cage_name):
    global root, video_path, video_ts_path, cage
    cage = cage_name
    root = f"/media/bs001r/watchtower_tmp/{cage}"
    video_path = f"{root}/videos"
    video_ts_path = f"{root}/video_timestamps"

def get_cross_frames(cut_dict, camera):
    buf = video_cut_buffer * fps
    frame_start = cut_dict[f"{camera}_frame_start"]
    frame_end = cut_dict[f"{camera}_frame_end"]
    cut_start = max(frame_start - buf, 1)
    cut_end = frame_end + buf # it's ok to go over the video limit, will deal with that later
    return (cut_start, cut_end)

def extract_frames(v_filename, cross_frames, camera, start_time, out_path):
    video = cv2.VideoCapture(v_filename)
    cut_dict = {c:[] for c in cross_frames} # empty list is to hold the frames
    frame_num = 0
    counter = 0
    to_delete = None
    print(f"From video file: {v_filename}")
    while len(cut_dict) > 0:
        frame_num += 1
        ret, frame = video.read()
        for cross, frame_list in cut_dict.items():
            c_start, c_end = cross
            if frame_num >= c_start and frame_num <= c_end:
                frame_list.append(frame)
            if len(frame_list) == (c_end - c_start): # got all frames for this clip, write it so I don't jam up memory
                fname = f'{out_path}/{cage}_{camera}_startAt{start_time}_frame{cross[0]}-{cross[1]}.mp4'
                if counter % 3 == 0:
                    print(f"writing the {counter}th video: {fname} at frame {frame_num}")
                out_v = cv2.VideoWriter(fname, cv2.VideoWriter_fourcc(*'mp4v'), fps, (frame_list[0].shape[1], frame_list[0].shape[0]))
                for frame in frame_list:
                    out_v.write(frame)
                out_v.release()
                counter += 1
                to_delete = cross
        if to_delete is not None:
            del cut_dict[to_delete]
            to_delete = None
        if not ret:
            break

def cut_cross_clips(timestamp_csv, cross_dicts, camera, cage):
    initialized_variables(cage)
    global root, video_path, video_ts_path
    # timestamp_csv: /media/bs001r/watchtower_tmp/cage3/video_timestamps/cage3-camera1_2024-08-14_04-23-42_sync_timestamp.csv
    base = timestamp_csv.replace(video_ts_path, "").replace(ts_postfix, "")
    # base looks like "/cage3-camera1_2024-08-14_04-23-42"
    vid = f"{video_path}{base}{vid_postfix}"
    start_time = base.split('_')[-2] + '_' + base.split('_')[-1]
    out_folder = f'{root}/cross_clips/{start_time}/{camera}'
    print(f"Outputting into {out_folder}")
    os.makedirs(out_folder, exist_ok=True)
    cross_frames = [get_cross_frames(c_dict, camera) for c_dict in cross_dicts]
    extract_frames(vid, cross_frames, camera, start_time, out_folder)

def cut_video_from_rungTouch_obj(rungTouch_obj_file, cage):
    with open(rungTouch_obj_file, 'rb') as f:
        rungTouch_obj = pickle.load(f)
    cross_dicts = rungTouch_obj["valid_crosses"]
    cut_cross_dicts = []
    for cross_dict in cross_dicts:
        if cross_dict["cross_duration"] < 120: # considered a normal cross
            cut_cross_dicts.append(cross_dict)
        # skip videos that are too long (something is usually wrong)
        else:
            print("This cross looks suspecious, skipping")
            print(cross_dict)
        # else:
        #     print("This cross looks suspecious")
        #     print(cross_dict)
        #     choice = "none"
        #     while choice not in ['skip', 'cut']:
        #         choice = input("enter 'skip' if you want skip it; enter 'cut' if you want to proceed")
        #     if choice == "skip":
        #         continue
        #     elif choice == "cut":
        #         cut_cross_dicts.append(cross_dict)
    if len(cut_cross_dicts) == 0:
        return 0 # error status 0 -> no error
    for camera, timestamp_file in zip(["camera1", "camera2"], [rungTouch_obj['video_0x5B_exist'], rungTouch_obj['video_0x5A_exist']]):
        if not timestamp_file:
            print(f"{rungTouch_obj_file} does not have {camera}")
        elif timestamp_file == "sync_broken":
            print(f"{rungTouch_obj_file} => {camera} has broken sync, need further investigation")
        else:
            cut_cross_clips(timestamp_file, cut_cross_dicts, camera, cage)
    return 0 # error status 0 -> no error

