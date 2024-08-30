import glob
import csv
import os
from datetime import datetime, timedelta
import numpy as np

# you don't need to change these variables
fps = 60
video_length = 300
vid_postfix = ".h264"
num_rungs = 10
video_cut_buffer = 2 # 2 seconds
rung_sampling_Hz = 1000
ts_postfix = "_sync_timestamp.csv"
ladder_csv_postfix = "_digital.csv"
frame_cant_find_err = "frame not in"

def find_ranges(arr, offset = 0):
    ranges = []
    start = -1
    for i, value in enumerate(arr):
        if value == 1 and start == -1:
            start = i
        elif value == 0 and start > -1:
            ranges.append((start + offset, i - 1 + offset))
            start = -1
    # To handle the case where the array ends with a sequence of 1s
    if start > -1:
        ranges.append((start + offset, len(arr) - 1 + offset))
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

def is_intersect(interval1, interval2):
    start1, end1 = interval1
    start2, end2 = interval2
    return start1 <= end2 and end1 >= start2

def read_csv(f_name):
    out = [row for row in csv.reader(open(f_name, newline=''))]
    return out

def find_video_timestamps(directory, target_time_str, video_length = 300, digital_length = 1800, buffer = 10):
    time_forward, time_backward = video_length + buffer, digital_length + buffer
    target_time = datetime.strptime(target_time_str, '%Y-%m-%d_%H-%M-%S')
    start_time = target_time - timedelta(seconds=time_forward)
    end_time = target_time + timedelta(seconds=time_backward)
    matching_files = []
    print(directory)
    for filename in glob.glob(f"{directory}/*{ts_postfix}"):
        try:
            # videos are like: /media/bs001r/watchtower_tmp/cage3/camera2_video_timestamps/cage3-camera2_2024-08-21_13-24-54.h264
            str_list = filename.replace(directory, "").split('_')
            file_time = datetime.strptime(str_list[1] + '_' + str_list[2], '%Y-%m-%d_%H-%M-%S')
            if start_time <= file_time <= end_time:
                matching_files.append((filename, file_time))
        except (IndexError, ValueError):
            # Skip files that don't match the expected format
            continue
    matching_files.sort(key=lambda x: x[1])
    return matching_files

def match_frames(touch_data, sync_mat):
    for i in range(len(sync_mat) - 1):
        sample_range = np.arange(sync_mat[i][0], sync_mat[i+1][0] + 1)
        frame_range_cam1 = np.linspace(sync_mat[i][1], sync_mat[i+1][1], len(sample_range))
        frame_range_cam2 = np.linspace(sync_mat[i][2], sync_mat[i+1][2], len(sample_range))
        touch_data['frame_camera1'][sample_range] = frame_range_cam1
        touch_data['frame_camera2'][sample_range] = frame_range_cam2
    return touch_data

def get_state_machine(rungTouch_arr, num_samples):
    minimum_blick_interval = 5000 # 5s, prevents fast switching between idle and short state after mice breaks the beam and before it touches any rungs
    touched = ((rungTouch_arr['touch_0x5A'] > 0) & (rungTouch_arr['touch_0x5A'] < 2000)) | ((rungTouch_arr['touch_0x5B'] > 0) & (rungTouch_arr['touch_0x5B'] < 2000))
    state_arr = []
    cur_state = 0 # default to idle
    last_state_change_idx = 0
    # I used binary to represent beam state
    b_arr = rungTouch_arr['beam_state']
    for i in range(num_samples):
        beam_binary = f'{b_arr[i]:03b}'
        if cur_state == 0: # 0 -> idle
            if beam_binary[0] == '1' or beam_binary[2] == '1': # left or right beam broken
                cur_state = 1 # switch to short
                last_state_change_idx = i
        elif cur_state == 1: # 1 -> short
            if ((last_state_change_idx - i) > minimum_blick_interval) and touched[i] == 0:
                cur_state = 0 # switch back to idle
                last_state_change_idx = i
            if beam_binary[1] == '1':
                cur_state = 2 # switch to long
                last_state_change_idx = i
        elif cur_state == 2:
            if ((last_state_change_idx - i) > minimum_blick_interval) and touched[i] == 0:
                cur_state = 0 # switch back to idle
                last_state_change_idx = i
        state_arr.append(cur_state)
    state_arr = np.array(state_arr).astype("int")
    return state_arr

def create_align_matrix(rungTouch_file):
    structured_array_dtypes = [
        ('sample_idx', np.uint32), ('timestamp', np.float64),
        ('sync_signal', np.uint8), ('beam_state', np.uint8),
        ('beam_left', np.uint8), ('beam_middle', np.uint8),
        ('beam_right', np.uint8), ('state_machine', np.uint8),
        ('touch_0x5A', np.uint16), ('touch_0x5B', np.uint16), ('light_state', np.uint8),
        ('frame_camera1', np.uint32), ('frame_camera2', np.uint32)
    ]
    tmp = np.array(read_csv(rungTouch_file)[1:]).T
    num_samples = tmp.shape[1]
    ra = np.empty(num_samples, dtype=structured_array_dtypes) # ra for Rung Touch Array
    ra['sample_idx'] = np.arange(1, num_samples + 1)
    ra['timestamp'] = tmp[0].astype("float64")
    ra['sync_signal'] = tmp[1].astype("int")
    ra['beam_state'] = tmp[2].astype("int")
    for i, state in enumerate(ra['beam_state']):
        ra['beam_left'][i], ra['beam_middle'][i], ra['beam_right'][i] = [int(x) for x in f'{state:03b}']
    ra['touch_0x5A'] = tmp[3].astype("int")
    ra['touch_0x5B'] = tmp[4].astype("int")
    ra['light_state'] = tmp[5].astype("int")
    ra['state_machine'] = get_state_machine(ra, num_samples) # 0 for idle, 1 for short, and 2 for long
    return ra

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

def flatten(list_of_lists):
    return [item for sublist in list_of_lists for item in sublist]

def get_rungTouch_interval(decimal_list, start_time = 0):
    # first, revert the decimal representation of 10 rung touch back to binary
    # It's a 10 rung * number of samples 2D list
    recovered_touch = np.zeros((num_rungs, len(decimal_list)))
    for i, touch in enumerate(decimal_list):
        if touch > (2 ** num_rungs + 1): # at the beginning of each recording, the SDA communication gives out big numbers, ignore it
            continue
        binary_rep = f'{touch:0{num_rungs}b}'
        for j in range(num_rungs):
            if binary_rep[num_rungs - j - 1] == '1': # 0000000001 means rung 1 was touch, need to revert it
                recovered_touch[j][i] = 1
    # now get the inverval of touch for each rung
    touch_intervals = [find_ranges(rung, offset=start_time) for rung in recovered_touch]
    out_intervals = []
    for rung in touch_intervals:
        out_intervals.append([x for x in rung if x[1] - x[0] < 60 * rung_sampling_Hz]) # if a rung is touch for more than a minute, it's not likely to be a mouse touching it
    return out_intervals

def overlap_merging(list_of_tuples, grace_value = 0):
    sorted_list = sorted(list_of_tuples, key=lambda x: x[0])
    merged_list = []
    for start, end in sorted_list:
        if not merged_list or start > merged_list[-1][1] + grace_value:
            merged_list.append((start, end))
        else:
            merged_list[-1] = (merged_list[-1][0], max(merged_list[-1][1], end))
    return merged_list

def jitter_free_TI(rungTouch_arr, start, end, side = "0x5A", grace = 50): # TI: touch interval
    ''' assumes that an animal cannot touch -> lift -> touch again in less than 50 milli seconds'''
    ten_rung_touch = get_rungTouch_interval(rungTouch_arr[f"touch_{side}"][start:end], start_time = start)
    merged_touch = [overlap_merging(x, grace_value=grace) for x in ten_rung_touch]
    return(merged_touch)

def get_sync_start_duration(df, sample_freq, sync_col=1, offset = 0):
    sync_signal = [int(x[sync_col]) for x in df]
    sync_frames = find_ranges(sync_signal, offset = offset)
    sync_info = [(x[0], round((x[1] - x[0])/sample_freq*2)/2 ) for x in sync_frames] # (sampling start point, sync signal length [seconds])
    return sync_info

def get_timestamp_df(ts_file):
    df = np.array(read_csv(ts_file)[1:])
    filename_col = np.full((df.shape[0], 1), ts_file)
    df = np.hstack((df, filename_col))
    return df

def alignment_core(rung_sync, vid_sync):
    assert len(rung_sync) <= len(vid_sync), f"I assume len(rung_sync) < len(vid_sync), but I got {len(rung_sync)} and {len(vid_sync)}"
    short_arr = [x[1] for x in rung_sync]
    long_arr = [x[1] for x in vid_sync]
    min_diff = float('inf')
    best_shift = 0
    for i in range(len(long_arr) - len(short_arr) + 1):
        trimmed_long = long_arr[i:i+len(short_arr)]
        diff_arr = [x - y for x, y in zip(trimmed_long, short_arr)]
        diff = np.sum(np.abs(diff_arr))
        if diff < min_diff:
            min_diff = diff
            best_shift = i
    vid_sync_aligned = vid_sync[best_shift: best_shift+len(rung_sync)]
    sync_mat = np.array([rung_sync, vid_sync_aligned]).T
    return sync_mat, min_diff, best_shift

# sync_mat, min_diff, best_shift = alignment_core(rung_sync, vid_sync)

def align_to_videos(rungTouch_arr, timestamps_files_times, camera): # camera must be "camera1" or "camera2"
    sync_missing, sm_error_code = 0, -33
    append_syn_pulse = (sm_error_code, 3) # start at -33 sample (undefined), last 3 seconds
    for i in range(1, len(timestamps_files_times)):
        ts_file, time = timestamps_files_times[i]
        last_ts_file, last_time = timestamps_files_times[i-1]
        file_gap = time - last_time
        if time < last_time:
            print(f"ERROR, timestamps files are not sorted correctly: {timestamps_files_times}")
        if timedelta(seconds=30) > file_gap > timedelta(seconds=5): # recording broke, start new video
            print(ts_file, " and ", last_ts_file, " are greater than 5 seconds apart, probably recording broke, start new video")
            print(f"appending 0, 1, or 2 three-second sync pulses after the {i}th video")
            sync_missing = i
            break
    rung_sync = get_sync_start_duration(rungTouch_arr, rung_sampling_Hz, sync_col=2)
    sync_mat, min_diff, best_shift = None, 10, None # 10s difference in sync pulse is what I tolerate
    if sync_missing == 0:
        ts_df = []
        # /media/bs001r/watchtower_tmp/cage2/camera2_video_timestamps/cage2-camera2_2024-08-26_01-30-43_sync_timestamp.csv
        for file_time in timestamps_files_times:
            ts_df += read_csv(file_time[0])[1:]
        vid_sync = get_sync_start_duration(ts_df, fps, offset = int(ts_df[0][-1]))
        if len(rung_sync) > len(vid_sync):
            print(f"I assume len(rung_sync) < len(vid_sync), but I got {len(rung_sync)} and {len(vid_sync)}, failed")
            return sync_missing, "more_rung_sync_than_vid_sync", rungTouch_arr
        sync_mat, min_diff, best_shift = alignment_core(rung_sync, vid_sync)
    else:
        for num_pulse in range(3):
            vid_sync = []
            for i, file_time in enumerate(timestamps_files_times):
                vid_sync += get_sync_start_duration(read_csv(file_time[0])[1:], fps)
                if i == sync_missing:
                    vid_sync += [append_syn_pulse] * num_pulse
            if len(rung_sync) > len(vid_sync):
                print(f"I assume len(rung_sync) < len(vid_sync), but I got {len(rung_sync)} and {len(vid_sync)},failed")
                return sync_missing, "more_rung_sync_then_vid_sync", rungTouch_arr
            tmp_sync_mat, tmp_min_diff, tmp_best_shift = alignment_core(rung_sync, vid_sync)
            if min_diff < tmp_min_diff:
                sync_mat, min_diff, best_shift = tmp_sync_mat, tmp_min_diff, tmp_best_shift
    if min_diff > 12:
        print(f"The error in sync is too great, giving up. Here is {camera} sync:")
        print(vid_sync)
        print("here is rung sync")
        print(rung_sync)
        return sync_missing, "sync_error_too_great", rungTouch_arr
    else:
        sc_sync, pulse_length_sync = sync_mat # sc_sync for "sample count sync"
        for i in range(len(sc_sync) - 1):
            if sc_sync[i][1] != sm_error_code and sc_sync[i+1][1] != sm_error_code:
                sample_range = np.arange(sc_sync[i][0], sc_sync[i+1][0] + 1).astype("int")
                cam_frame_range = np.linspace(sc_sync[i][1], sc_sync[i+1][1], len(sample_range))
                rungTouch_arr[f'frame_{camera}'][sample_range] = cam_frame_range
    return sync_missing, "good", rungTouch_arr

root = "/media/bs001r/watchtower_tmp/cage3"
rungTouch_file = f'{root}/touch_digital/cage3-ladder_startAt_2024-08-21_20-18-53_digital.csv'