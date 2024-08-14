# conda activate /hlabhome/chopra.r/.conda/envs/chopravi/

import cv2
import os
import sys
from post_processing_utils import *

def get_cross_frames(cross, camera, rungTouch_arr):
    buf = video_cut_buffer * fps
    frame_start = rungTouch_arr[f"frame_{camera}"][cross[0]]
    frame_end = rungTouch_arr[f"frame_{camera}"][cross[1]]
    cut_start = max(frame_start - buf, 1)
    cut_end = frame_end + buf # it's ok to go over the video limit, will deal with that later
    return (cut_start, cut_end)

def extract_frames(v_filename, cross_frames, camera, out_path):
    video = cv2.VideoCapture(v_filename)
    cut_dict = {c:[] for c in cross_frames} # empty list is to hold the frames
    print(cut_dict)
    frame_num = 0
    counter = 0
    to_delete = None
    while len(cut_dict) > 0:
        frame_num += 1
        ret, frame = video.read()
        for cross, frame_list in cut_dict.items():
            c_start, c_end = cross
            if frame_num >= c_start and frame_num <= c_end:
                frame_list.append(frame)
            if len(frame_list) == (c_end - c_start): # got all frames for this clip, write it so I don't jam up memory
                fname = f'{out_path}/{cage}_{camera}_startAt{time}_frame{cross[0]}-{cross[1]}.mp4'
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

def cut_cross_clips(ts, rungTouch_arr, camera):
    valid_crosses = get_valid_crosses(rungTouch_arr)
    cross_frames = [get_cross_frames(cross, camera, rungTouch_arr) for cross in valid_crosses]
    vid = ts.replace(video_ts_path, video_path).replace(ts_postfix, vid_postfix)
    v_folder = f'{root}/cross_clips/{camera}'
    print(f"Outputting into {v_folder}")
    os.makedirs(v_folder, exist_ok=True)
    extract_frames(vid, cross_frames, camera, v_folder)




time = "2024-08-12_14-06-55"
rungTouch_file = f"{ladder_csv_prefix}{time}{ladder_csv_postfix}"
camera_timestamps = find_files_within_time_range(video_ts_path, time)

err_msg = "I don't have 2 cameras, check time {time}, I have {camera_timestamps} instead"
assert len(camera_timestamps) == 2, err_msg

camera_1_ts, camera_2_ts = [f"{video_ts_path}/{f}" for f in camera_timestamps]
rungTouch_arr = align_samples(rungTouch_file, camera_1_ts, camera_2_ts)

cut_cross_clips(camera_1_ts, rungTouch_arr, "camera1")
cut_cross_clips(camera_2_ts, rungTouch_arr, "camera2")

