# conda activate /hlabhome/chopra.r/.conda/envs/chopravi/

import cv2
import os
import pickle
from post_pro_utils import *

buf = video_cut_buffer * fps
vid_frameNum_dict = {}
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
                        print(f"written {len(videos_written)}th video: {short_fname} at frame {frame_num}")
                    to_delete = cross
                    cut_dict['cross_frames'] = []
                    # del cut_dict['cross_frames']
    return videos_written

def count_lines(filename):
    if filename not in vid_frameNum_dict:
        with open(filename) as f:
            vid_frameNum_dict[filename] = len(f.readlines())
    return vid_frameNum_dict[filename]

def get_cut_dict(cross_dict, camera):
    if f'inVideo_frame_start_end_{camera}' not in cross_dict.keys():
        print(f"no video aligned for cross at sample {cross_dict['cross_start']} - {cross_dict['cross_end']}")
        # print(cross_dict)
        return False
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
    cut_s = max(inVideo_start_end[0][0] -buf, 1)
    cut_e = inVideo_start_end[-1][1] + buf
    if len(vid_files) == 1:
        cut_e = min(cut_e, count_lines(timestamp_files[0]) - 1)
        cut_dict["cut_start_end"] = [(cut_s, cut_e)]
        cut_dict['expected_frames'] = cut_e - cut_s
    elif len(vid_files) == 2:
        first_vid_end = inVideo_start_end[0][1]
        cut_dict["cut_start_end"] = [(cut_s, first_vid_end), (1, cut_e)]
        cut_dict['expected_frames'] = first_vid_end - cut_s + cut_e - 1
    else:
        print("unknown error, check cross:")
        print(cross_dict)
        return False
    return cut_dict

def extract_cross_clips(cross_dicts, camera, cage, rungTouch_obj_start):
    cut_dicts = {}
    for cross_dict in cross_dicts:
        if cross_dict["cross_duration"] > 60:
            print(f"This cross is too long: {cross_dict['cross_duration']}, skipping")
            continue
        cd = get_cut_dict(cross_dict, camera)
        if cd:
            cut_dicts[cd['cross_start_end']] = cd
    if len(cut_dicts) == 0:
        print("no cross to cut, stop here")
        return [[], {}] # error status 0 -> no error
    else:
        clips = cut_cross_clips(cut_dicts, camera, cage, rungTouch_obj_start)
    return clips, cut_dicts

def cut_video_from_rungTouch_obj(rungTouch_obj_file, animal):
    with open(rungTouch_obj_file, 'rb') as f:
        rungTouch_obj = pickle.load(f)
    rungTouch_obj_start = rungTouch_obj['start_date_time'].strftime('%Y-%m-%d_%H-%M-%S')
    cross_dicts = rungTouch_obj["valid_crosses"]
    camera1_clips, cut_dicts_camera1 = extract_cross_clips(
        cross_dicts, "camera1", animal, rungTouch_obj_start)
    camera2_clips, cut_dicts_camera2 = extract_cross_clips(
        cross_dicts, "camera2", animal, rungTouch_obj_start)
    print(len(camera1_clips), len(camera2_clips))
    return camera1_clips, camera2_clips

# animal = "RCC00020"
# rungTouch_obj_file = f'/media/bs001r/watchtower_tmp/{animal}/rungTouch_objs/rungTouch_{animal}_2024-09-11_20-27-04_To_2024-09-11_20-57-04.pkl'
# cut_video_from_rungTouch_obj(rungTouch_obj_file, animal)
