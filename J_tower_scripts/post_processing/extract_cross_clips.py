# conda activate /hlabhome/chopra.r/.conda/envs/chopravi/

import cv2
import os
import pickle
from post_pro_utils import *

# root, video_path, video_ts_path, ladder_csv_prefix, cage = None, None, None, None, None # needs to know which cage

buf = video_cut_buffer * fps

# def initialized_variables(camera, cage_name):
#     global root, video_path, video_ts_path, cage, buf
#     cage = cage_name
#     root = f"/media/bs001r/watchtower_tmp/{cage_name}"
#     video_path = f"{root}/{camera}_videos"
#     video_ts_path = f"{root}/{camera}_video_timestamps"

def get_cross_frames(cut_dict, camera):
    frame_start = cut_dict[f"{camera}_frame_start"]
    frame_end = cut_dict[f"{camera}_frame_end"]
    cut_start = max(frame_start - buf, 1)
    cut_end = frame_end + buf # it's ok to go over the video limit, will deal with that later
    return (cut_start, cut_end)

def cut_cross_clips(cut_dicts, camera, cage, rungTouch_obj_start):
root = f"/media/bs001r/watchtower_tmp/{cage}"
out_path = f'{root}/cross_clips/{rungTouch_obj_start}/{camera}'
print(f"Outputting into {out_path}")
os.makedirs(out_path, exist_ok=True)
vids_with_cross = []
videos_written = []
for cut_dict in cut_dicts.values():
    for vid in cut_dict['video_files']:
        if vid not in vids_with_cross:
            vids_with_cross.append(vid)
for vid in vids_with_cross:
    cut_dicts_in_vid = {}
    for cross, cd in cut_dicts.items():
        if vid in cd['video_files']:
            cut_dicts_in_vid[cross] = cd
    video = cv2.VideoCapture(vid)
    frame_num = 0
    to_delete = None
    print(f"From video file: {vid}")
    while len(cut_dicts_in_vid) > 0:
        frame_num += 1
        ret, frame = video.read()
        if not ret:
            print(f"video {vid} finished")
            break
        if to_delete:
            ''' can't delete immediately after writting the video.
            If we do that, we will get:
            RuntimeError: dictionary changed size during iteration
            '''
            del cut_dicts_in_vid[to_delete]
            to_delete = None
        for cross, cut_dict in cut_dicts_in_vid.items():
            which_video = cut_dict["video_files"].index(vid)
            frame_start, frame_end = cut_dict['cut_start_end'][which_video]
            if frame_num >= frame_start and frame_num <= frame_end:
                cut_dict['cross_frames'].append(frame)
            if len(cut_dict['cross_frames']) == cut_dict['expected_frames']: # write frames to free up memory
                fname = f'{out_path}/{cage}_{camera}_startAt{rungTouch_obj_start}_sample{cross[0]}-{cross[1]}.mp4'
                frame0 = cut_dict['cross_frames'][0]
                out_v = cv2.VideoWriter(fname, cv2.VideoWriter_fourcc(*'mp4v'), fps,
                                        (frame0.shape[1], frame0.shape[0]))
                for frame in cut_dict['cross_frames']:
                    out_v.write(frame)
                out_v.release()
                videos_written.append(fname)
                if len(videos_written) % 3 == 1:
                    short_fname = fname.split("/")[-1]
                    print(f"writen {len(videos_written)}th video: {short_fname} at frame {frame_num}")
                to_delete = cross
                cut_dict['cross_frames'] = []
                del cut_dict['cross_frames']
    return videos_written

def get_cut_dict(cross_dict, camera):
    inVideo_start_end = cross_dict[f'inVideo_frame_start_end_{camera}']
    timestamp_files = cross_dict[f'video_files_{camera}']
    vid_files = [x.replace("video_timestamps", "videos").replace(ts_postfix, ".h264") for x in timestamp_files]
    if not timestamp_files:
        return False # video file is missing, don't cut any video
    for f in timestamp_files:
        if frame_cant_find_err in f:
            return False
    cut_dict = {'camera' : camera,
                'video_files' : vid_files,
                'cross_start_end' : (cross_dict['cross_start'], cross_dict['cross_end']),
                'inVideo_start_end' : inVideo_start_end,
                'cross_frames' : []
                }
    first_vid_end = inVideo_start_end[0][1]
    cut_s = max(inVideo_start_end[0][0] - buf, 1)
    cut_e = min(inVideo_start_end[-1][1] + buf, first_vid_end)
    if len(vid_files) == 1:
        cut_dict["cut_start_end"] = [(cut_s, cut_e)]
        cut_dict['expected_frames'] = cut_e - cut_s
    elif len(vid_files) == 2:
        old_first_vid_end = inVideo_start_end[0][1]
        cut_dict["cut_start_end"] = [(cut_s, old_first_vid_end), (1, cut_e)]
        cut_dict['expected_frames'] = cut_e - old_first_vid_end + cut_s
    else:
        print("unknown error, check cross:")
        print(cross_dict)
        return False
    return cut_dict

def cut_video_from_rungTouch_obj(rungTouch_obj_file, cage):
with open(rungTouch_obj_file, 'rb') as f:
    rungTouch_obj = pickle.load(f)
rungTouch_obj_start = rungTouch_obj['start_date_time'].strftime('%Y-%m-%d_%H-%M-%S')
cross_dicts = rungTouch_obj["valid_crosses"]
cut_dicts_camera1 = {}
cut_dicts_camera2 = {}
for cross_dict in cross_dicts:
    if cross_dict["cross_duration"] < 120: # considered a normal cross
        cd_cam1 = get_cut_dict(cross_dict, "camera1")
        if cd_cam1:
            cut_dicts_camera1[cd_cam1['cross_start_end']] = cd_cam1
        cd_cam2 = get_cut_dict(cross_dict, "camera2")
        if cd_cam2:
            cut_dicts_camera2[cd_cam2['cross_start_end']] = cd_cam2
    # skip videos that are too long (something is usually wrong)
    else:
        print("This cross is too long, skipping")
        print(cross_dict)
if len(cut_dicts_camera1) == 0 and len(cut_dicts_camera2) == 0:
    print("no cross to cut, stop here")
    return 0 # error status 0 -> no error
camera1_video_written = cut_cross_clips(cut_dicts_camera1, "camera1", cage, rungTouch_obj_start)
camera2_video_written = cut_cross_clips(cut_dicts_camera2, "camera2", cage, rungTouch_obj_start)
print(len(camera1_video_written), len(camera2_video_written))
return 0

# cut_video_from_rungTouch_obj('/media/bs001r/watchtower_tmp/cage2/cross_clips/rungTouch_cage2_2024-08-26_01-34-21_To_2024-08-26_02-04-21.pkl', "cage2")
