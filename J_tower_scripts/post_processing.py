# conda activate /hlabhome/chopra.r/.conda/envs/chopravi/

import cv2
import glob
import csv
import os
from datetime import datetime, timedelta
import numpy as np

fps = 50
video_cut_buffer = 2 # 2 seconds

cage = "cage3"
root = f"/media/bs001r/watchtower_tmp/{cage}"
video_path = f"{root}/videos"
vid_postfix = ".h264"
video_ts_path = f"{root}/video_timestamps"
ts_postfix = "_sync_timestamp.csv"
ladder_csv_prefix = f"{root}/touch_digital/{cage}-ladder_startAt_"
ladder_csv_postfix = "_digital.csv"

def find_ranges(arr):
    ranges = []
    start = -1
    for i, value in enumerate(arr):
        if value == 1 and start == -1:
            start = i
        elif value == 0 and start > -1:
            ranges.append((start, i - 1))
            start = -1
    # To handle the case where the array ends with a sequence of 1s
    if start > -1:
        ranges.append((start, len(arr) - 1))
    return ranges

def range_grouping(numbers, grace = 1):
    grouped_ranges = []
    start_range = numbers[0]
    end_range = numbers[0]
    for num in numbers[1:]:
        if num - end_range <= grace:
            end_range = num
        else:
            grouped_ranges.append((start_range, end_range))
            start_range = num
            end_range = num
    # Add the last range to the list
    grouped_ranges.append((start_range, end_range))
    return grouped_ranges

def read_csv(f_name):
    out = [row for row in csv.reader(open(f_name, newline=''))]
    return out

def find_files_within_time_range(directory, target_time_str, time_range_seconds=3):
    target_time = datetime.strptime(target_time_str, '%Y-%m-%d_%H-%M-%S')
    start_time = target_time - timedelta(seconds=time_range_seconds)
    end_time = target_time + timedelta(seconds=time_range_seconds)
    matching_files = []
    for filename in os.listdir(directory):
        try:
            timestamp_str = filename.split('_')[1] + '_' + filename.split('_')[2]
            file_time = datetime.strptime(timestamp_str, '%Y-%m-%d_%H-%M-%S')
            if start_time <= file_time <= end_time:
                matching_files.append(filename)
        except (IndexError, ValueError):
            # Skip files that don't match the expected format
            continue
    matching_files.sort()
    return matching_files

def get_sample_range(csv_file, sync_col=1, print_start_range_diff = False):
    csv = read_csv(csv_file)[1:] # csv without header
    sync_signal = [int(x[sync_col]) for x in csv]
    sync_frames = find_ranges(sync_signal)
    start_ranges = [x[0] for x in sync_frames]
    if print_start_range_diff:
        diff = []
        abnormality = 0
        for i in range(len(start_ranges) - 1):
            interval = start_ranges[i + 1] - start_ranges[i]
            if interval != 600 and interval != 10000:
                diff.append(interval)
                abnormality += min(abs(interval - 600), abs(interval - 10000))
        print(diff, "abnormality: ", abnormality)
    return start_ranges

def match_frames(touch_data, sync_mat):
    for i in range(len(sync_mat) - 1):
        sample_range = np.arange(sync_mat[i][0], sync_mat[i+1][0] + 1)
        frame_range_cam1 = np.linspace(sync_mat[i][1], sync_mat[i+1][1], len(sample_range))
        frame_range_cam2 = np.linspace(sync_mat[i][2], sync_mat[i+1][2], len(sample_range))
        touch_data['frame_camera1'][sample_range] = frame_range_cam1
        touch_data['frame_camera2'][sample_range] = frame_range_cam2
    return touch_data

def create_align_matrix(rungTouch_file):
    structured_array_dtypes = [
        ('sample_idx', np.uint32), ('timestamp', np.float64),
        ('sync_signal', np.uint8), ('beam_state', np.uint8),
        ('touch_0x5A', np.uint16), ('touch_0x5B', np.uint16), ('light_state', np.uint8),
        ('frame_camera1', np.uint32), ('frame_camera2', np.uint32)
    ]
    tmp = np.array(read_csv(rungTouch_file)[1:]).T
    num_samples = tmp.shape[1]
    rungTouch_arr = np.empty(num_samples, dtype=structured_array_dtypes)
    rungTouch_arr['sample_idx'] = np.arange(1, num_samples + 1)
    rungTouch_arr['timestamp'] = tmp[0].astype("float64")
    rungTouch_arr['sync_signal'] = tmp[1].astype("int")
    rungTouch_arr['beam_state'] = tmp[2].astype("int")
    rungTouch_arr['touch_0x5A'] = tmp[3].astype("int")
    rungTouch_arr['touch_0x5B'] = tmp[4].astype("int")
    rungTouch_arr['light_state'] = tmp[5].astype("int")
    return rungTouch_arr

def align_samples(rungTouch_file, camera_1_ts, camera_2_ts):
    rungTouch_arr = create_align_matrix(rungTouch_file)
    # get_sample_range(x, print_start_range_diff = True)
    sync_epoch = [get_sample_range(x, print_start_range_diff = True) for x in [rungTouch_file, camera_1_ts, camera_2_ts]]
    sync_pulse_num = [len(x) for x in sync_epoch]
    assert len(set(sync_pulse_num)) == 1, f"The number of recorded sync pulse should be same in all devices, but I have {sync_pulse_num}"
    rungTouch_arr = match_frames(rungTouch_arr, np.array(sync_epoch).T)
    return rungTouch_arr

def extract_frames(v_filename, frames_of_crosses):
    video = cv2.VideoCapture(v_filename)
    buf = video_cut_buffer * fps
    end_frame = frames_of_crosses[-1][1] + buf
    f_crosses = frames_of_crosses.copy()
    videos_frames = {} # key: (start, end in frame numbers); val: frames_this_v (each element is an extracted frames)
    frames_this_v = []
    for i in range(end_frame + 1):
        ret, frame = video.read()
        if not ret:
            videos_frames[frames_of_crosses[-1]] = frames_this_v
            break # end of video file
        for cross in f_crosses:
            s, e = cross # start, end
            if i < max(s - buf, 1):
                break
            elif i < e + buf:
                frames_this_v.append(frame)
            else:
                f_crosses.remove(cross)
                videos_frames[cross] = frames_this_v
                frames_this_v = []
    video.release()
    del frames_this_v # free up memory
    return videos_frames

def get_frame_cut(rungTouch_arr, camera):
    touched = (rungTouch_arr['touch_0x5A'] != 0) | (rungTouch_arr['touch_0x5B'] != 0)
    touch_frames = list(set(rungTouch_arr[camera][touched]))
    touch_frames.sort()
    frame_range = range_grouping(touch_frames, grace = 3*fps)
    cut_range = [x for x in frame_range if x[1] - x[0] > 0.05*fps] # assume a minimum cross time of 0.05s
    return cut_range

def cut_cross_clips(ts, rungTouch_arr, camera):
    cuts = get_frame_cut(rungTouch_arr, f'frame_{camera}')
    vid = ts.replace(video_ts_path, video_path).replace(ts_postfix, vid_postfix)
    videos_frames = extract_frames(vid, cuts)
    v_folder = f'{root}/cross_clips/{camera}'
    print(vid)
    print(f"done extracting frame for video: {vid.strip(video_path)}, and outputting into {v_folder}")
    os.makedirs(v_folder, exist_ok=True)
    counter = 0
    for cross, v_frames in videos_frames.items():
        print(cross)
        fname = f'{v_folder}/{cage}_{camera}_startAt{time}_frame{cross[0]}-{cross[1]}.mp4'
        if counter % 33 == 0:
            print(f"writing the {counter}th video:", fname)
        out_v = cv2.VideoWriter(fname, cv2.VideoWriter_fourcc(*'mp4v'), fps, (v_frames[0].shape[1], v_frames[0].shape[0]))
        counter += 1
        for frame in v_frames:
            out_v.write(frame)
        out_v.release()

time = "2024-08-12_00-44-49"
rungTouch_file = f"{ladder_csv_prefix}{time}{ladder_csv_postfix}"
camera_timestamps = find_files_within_time_range(video_ts_path, time)

err_msg = "I don't have 2 cameras, check time {time}, I have {camera_timestamps} instead"
assert len(camera_timestamps) == 2, err_msg

camera_1_ts, camera_2_ts = [f"{video_ts_path}/{f}" for f in camera_timestamps]
rungTouch_arr = align_samples(rungTouch_file, camera_1_ts, camera_2_ts)

cut_cross_clips(camera_1_ts, rungTouch_arr, "camera1")
cut_cross_clips(camera_2_ts, rungTouch_arr, "camera2")

a = rungTouch_arr['touch_0x5A']
b = rungTouch_arr['touch_0x5B']
touched = ((a > 0) & (a < 2000)) | ((b > 0) & (b < 2000))
crosses = range_grouping(rungTouch_arr['sample_idx'][touched], grace = 200) # 0.2s air time allowance
valid_crosses = []
for c in crosses:
    start, end = c
    for state in rungTouch_arr['beam_state'][start:end]:
        # I used binary to represent beam state; left, middle, right are 1, 2, 4 respetively.
        # 2, 3, 6, 7 are all possible values where the middle beam is broken
        middle_beam_broken = [2, 3, 6, 7]
        if state in middle_beam_broken:
            valid_crosses.append(c)
            break

def get_cross_frames(cross, camera, rungTouch_arr):
    buf = video_cut_buffer * fps
    frame_start = rungTouch_arr[f"frame_{camera}"][cross[0]]
    frame_end = rungTouch_arr[f"frame_{camera}"][cross[1]]
    cut_start = max(frame_start - buf, 1)
    cut_end = frame_end + buf # it's ok to go over the video limit, will deal with that later
    return (cut_start, cut_end)

cross_frames = [get_cross_frames(cross, "camera1", rungTouch_arr) for cross in valid_crosses]
cut_dicts = [{c:[c[1] - c[0] - 1, []]} for c in cross_frames] # second empty list is to hold the frames

def extract_frames(v_filename, cross_frames):
    video = cv2.VideoCapture(v_filename)
    frame_num = 0
    while len(cut_dicts) > 0:
        frame_num += 1
        if counter % 1000 == 0:
            print(counter)
        ret, frame = video.read()
        if not ret:
            break
        frames_this_v.append(np.array(frame))

    for i in range(end_frame + 1):
        ret, frame = video.read()
        if not ret:
            videos_frames[frames_of_crosses[-1]] = frames_this_v
            break # end of video file
        for cross in f_crosses:
            s, e = cross # start, end
            if i < max(s - buf, 1):
                break
            elif i < e + buf:
                frames_this_v.append(frame)
            else:
                f_crosses.remove(cross)
                videos_frames[cross] = frames_this_v
                frames_this_v = []
    video.release()
    del frames_this_v # free up memory
    return videos_frames

def cut_cross_clips(ts, rungTouch_arr, camera):
    cuts = get_frame_cut(rungTouch_arr, f'frame_{camera}')
    vid = ts.replace(video_ts_path, video_path).replace(ts_postfix, vid_postfix)
    videos_frames = extract_frames(vid, cuts)
    v_folder = f'{root}/cross_clips/{camera}'
    print(vid)
    print(f"done extracting frame for video: {vid.strip(video_path)}, and outputting into {v_folder}")
    os.makedirs(v_folder, exist_ok=True)
    counter = 0
    for cross, v_frames in videos_frames.items():
        print(cross)
        fname = f'{v_folder}/{cage}_{camera}_startAt{time}_frame{cross[0]}-{cross[1]}.mp4'
        if counter % 33 == 0:
            print(f"writing the {counter}th video:", fname)
        out_v = cv2.VideoWriter(fname, cv2.VideoWriter_fourcc(*'mp4v'), fps, (v_frames[0].shape[1], v_frames[0].shape[0]))
        counter += 1
        for frame in v_frames:
            out_v.write(frame)
        out_v.release()


for cut_dict in cut_dicts:




tmp = rungTouch_arr[touched, ]
tmp[::500]



video = cv2.VideoCapture("/hlabhome/jimmy.zhong/J_tower/videos/camerapi1_2024-07-31_16-43-18.h264")
frames_this_v = []
counter = 0
while True:
    counter += 1
    if counter % 1000 == 0:
        print(counter)
    ret, frame = video.read()
    if not ret:
        break
    frames_this_v.append(np.array(frame))

video.release()
