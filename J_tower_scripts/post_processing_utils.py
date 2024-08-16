import glob
import csv
import os
from datetime import datetime, timedelta
import numpy as np

# you don't need to change these variables
fps = 50
vid_postfix = ".h264"
num_rungs = 10
video_cut_buffer = 2 # 2 seconds
rung_sampling_Hz = 1000
ts_postfix = "_sync_timestamp.csv"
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

def align_to_video(rungTouch_arr, rungTouch_file, camera_ts, camera): # camera should be "camera1" or "camera2"
    sync_broken = 0
    sync_epoch = [get_sample_range(x, print_start_range_diff = False) for x in [rungTouch_file, camera_ts]]
    sync_pulse_num = [len(x) for x in sync_epoch]
    if len(set(sync_pulse_num)) != 1:
        # The number of recorded sync pulses are different between devices, needs further correction!
        sync_broken = 1
        print(f"The number of recorded sync pulse should be same in all devices, but I have {sync_pulse_num}")
        return sync_broken, rungTouch_arr
    sync_mat = np.array(sync_epoch).T
    for i in range(len(sync_mat) - 1):
        sample_range = np.arange(sync_mat[i][0], sync_mat[i+1][0] + 1)
        cam_frame_range = np.linspace(sync_mat[i][1], sync_mat[i+1][1], len(sample_range))
        rungTouch_arr[f'frame_{camera}'][sample_range] = cam_frame_range
    return sync_broken, rungTouch_arr

def get_activate_time(rungTouch_arr, col = "touch_0x5A", num_sensors = 10):
    t = rungTouch_arr[col]
    if num_sensors == 1:
        return len(t[t>0])/1000
    t = t[(t < 2000) & (t > 0)]
    activate_duration = [0] * num_sensors
    for touch in t:
        binary_rep = f'{touch:0{num_sensors}b}'
        for i in range(num_sensors):
            if binary_rep[i] == '1':
                activate_duration[i] += 1
    return [x / rung_sampling_Hz for x in activate_duration]

def get_valid_crosses(rungTouch_arr):
    touched = ((rungTouch_arr['touch_0x5A'] > 0) & (rungTouch_arr['touch_0x5A'] < 2000)) | ((rungTouch_arr['touch_0x5B'] > 0) & (rungTouch_arr['touch_0x5B'] < 2000))
    valid_crosses = []
    if sum(touched) == 0:
        return valid_crosses
    crosses = range_grouping(rungTouch_arr['sample_idx'][touched], grace = 200) # 0.2s air time allowance
    for c in crosses:
        start, end = c
        end = end - 1 # indexing
        for state in rungTouch_arr['beam_state'][start:end]:
            # I used binary to represent beam state; left, middle, right are 1, 2, 4 respetively.
            # 2, 3, 6, 7 are all possible values where the middle beam is broken
            middle_beam_broken = [2, 3, 6, 7]
            if state in middle_beam_broken:
                valid_crosses.append((start, end))
                break
    return valid_crosses

def flatten(list_of_lists):
    return [item for sublist in list_of_lists for item in sublist]

# def align_samples(rungTouch_file, camera_1_ts, camera_2_ts):
#     rungTouch_arr = create_align_matrix(rungTouch_file)
#     # get_sample_range(x, print_start_range_diff = True)
#     sync_epoch = [get_sample_range(x, print_start_range_diff = True) for x in [rungTouch_file, camera_1_ts, camera_2_ts]]
#     sync_pulse_num = [len(x) for x in sync_epoch]
#     assert len(set(sync_pulse_num)) == 1, f"The number of recorded sync pulse should be same in all devices, but I have {sync_pulse_num}"
#     rungTouch_arr = match_frames(rungTouch_arr, np.array(sync_epoch).T)
#     return rungTouch_arr
