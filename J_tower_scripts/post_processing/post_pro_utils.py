import glob
import csv
from collections import deque
from datetime import datetime, timedelta
import numpy as np
import neuraltoolkit as ntk
import os

# you don't need to change these variables
fps = 60
video_length = 300
vid_postfix = ".h264"
num_rungs = 10
video_cut_buffer = 2 # 2 seconds
rung_sampling_Hz = 1000
fs = 25000 # ecube sampling rate
assert 1000000000 % fs == 0, 'It is assumed that the sampling rate evenly divides a second, if not this code ' \
                             'might not function precisely as expected.'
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

def find_video_timestamps(directory, target_time_str, video_length = 300,
                          digital_length = 1800, buffer = video_length):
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

def find_next_rungTouch_csv(directory, end_datetime, buffer=3):
    start_time = end_datetime - timedelta(seconds=buffer)
    end_time = end_datetime + timedelta(seconds=buffer)
    for filename in glob.glob(f"{directory}/*{ladder_csv_postfix}"):
        try:
            str_list = filename.replace(directory, "").split('_')
            file_time = datetime.strptime(str_list[1] + '_' + str_list[2], '%Y-%m-%d_%H-%M-%S')
            if start_time <= file_time <= end_time:
                return filename
        except (IndexError, ValueError):
            # Skip files that don't match the expected format
            continue
    raise FileNotFoundError(f"No ladder csv file found between {start_time} to {end_time}")

def create_align_matrix(rungTouch_file):
    structured_array_dtypes = [
        ('sample_idx', np.uint32), ('timestamp', np.float64),
        ('sync_signal', np.uint8), ('beam_state', np.uint8),
        ('beam_left', np.uint8), ('beam_middle', np.uint8),
        ('beam_right', np.uint8), ('state_machine', np.uint8),
        ('touch_0x5A', np.uint16), ('touch_0x5B', np.uint16), ('light_state', np.uint8),
        ('frame_camera1', np.uint32), ('frame_camera2', np.uint32),
        ('frame_timestamp_camera1', np.float64), ('frame_timestamp_camera2', np.float64),
        ('ecube_file_idx', np.uint32), ('ecube_local_sample_idx', np.uint32)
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

# df = read_csv("/media/bs001r/watchtower_tmp/RCC00020/camera1_video_timestamps/RCC00020-camera1_2024-09-13_11-44-58_sync_timestamp.csv")[1:]
def get_sync_start_duration(df, sample_freq, sync_col=1, offset = 0):
    sync_signal = [int(x[sync_col]) for x in df]
    sync_frames = find_ranges(sync_signal, offset = offset)
    sync_info = [(x[0], round((x[1] - x[0])/sample_freq*2)/2 ) for x in sync_frames] # (sampling start point, sync signal length [seconds])
    sync_info = [x for x in sync_info if x[1] > 0.5]
    return sync_info

# this is written like a DNA local alignment, Dynamic programming
def align_pulses_DP(rung_sync, video_sync, gap_open=10, gap_extend=10, match_reward = -1):
    r_sync, v_sync = [x[1] for x in rung_sync], [x[1] for x in video_sync]
    n = len(r_sync)
    m = len(v_sync)
    # Initialize DP matrix
    dp = np.zeros((n+1, m+1))
    trace = np.zeros((n+1, m+1), dtype=int)
    # Leading gaps: No penalty at the start of the alignment
    for i in range(1, n+1):
        dp[i][0] = 0  # No penalty for leading gaps in v_sync
    for j in range(1, m+1):
        dp[0][j] = 0  # No penalty for leading gaps in r_sync
    # Fill DP matrix
    for i in range(1, n+1):
        for j in range(1, m+1):
            mismatch = abs(r_sync[i-1] - v_sync[j-1])
            match_score = dp[i-1][j-1] + mismatch + match_reward
            gap_in_v_sync = dp[i-1][j] + (gap_extend if i > 1 else gap_open)
            gap_in_r_sync = dp[i][j-1] + (gap_extend if j > 1 else gap_open)
            dp[i][j] = min(match_score, gap_in_v_sync, gap_in_r_sync)
            # Traceback step
            if dp[i][j] == match_score:
                trace[i][j] = 1  # Match/Mismatch
            elif dp[i][j] == gap_in_v_sync:
                trace[i][j] = 2  # Gap in v_sync
            else:
                trace[i][j] = 3  # Gap in r_sync
    # Traceback to recover the alignment
    aligned_r_sync = []
    aligned_v_sync = []
    last_row_min = np.argmin(dp[n, :])
    last_col_min = np.argmin(dp[:, m])
    if dp[n, last_row_min] <= dp[last_col_min, m]:
        i, j = n, last_row_min
    else:
        i, j = last_col_min, m
    while i > 0 or j > 0:
        if i > 0 and j > 0 and trace[i][j] == 1:
            aligned_r_sync.append(r_sync[i-1])
            aligned_v_sync.append(v_sync[j-1])
            i -= 1
            j -= 1
        elif i > 0 and (j == 0 or trace[i][j] == 2):
            aligned_r_sync.append(r_sync[i-1])
            aligned_v_sync.append(-1)  # Gap in v_sync
            i -= 1
        else:
            aligned_r_sync.append(-1)  # Gap in r_sync
            aligned_v_sync.append(v_sync[j-1])
            j -= 1
    # Handle remaining elements: No penalty for trailing gaps
    while i > 0:
        aligned_r_sync.append(r_sync[i-1])
        aligned_v_sync.append(-1)
        i -= 1
    while j > 0:
        aligned_r_sync.append(-1)
        aligned_v_sync.append(v_sync[j-1])
        j -= 1
    aligned_r_sync.reverse()
    aligned_v_sync.reverse()
    return aligned_r_sync, aligned_v_sync, dp[n][m], trace

def remove_leading_gaps(aligned_r_sync, aligned_v_sync):
    # Find the first index where aligned_r_sync is not -1
    for idx, rung in enumerate(aligned_r_sync):
        if rung != -1:
            break
    return idx, aligned_r_sync[idx:], aligned_v_sync[idx:]

# camera must be "camera1" or "camera2"
# ra: rungTouch_arr
def align_to_videos(ra, timestamps_files_times, camera):
    sync_missing, sm_error_code = -51, -33
    rung_sync = get_sync_start_duration(ra, rung_sampling_Hz, sync_col=2)
    ts_df = []
    for file_time in timestamps_files_times:
        ts_df += read_csv(file_time[0])[1:]
    try:
        frame_idx_start = int(ts_df[0][2])
    except ValueError:
        raise ValueError(f"Local frame index start should be a int, but I got {ts_df[0][2]}")
    vid_sync = get_sync_start_duration(ts_df, fps, offset = frame_idx_start)
    if len(rung_sync) > len(vid_sync):
        print(f'''I assume len(rung_sync) < len(vid_sync), but
            got {len(rung_sync)} and {len(vid_sync)}, failed''')
        return sync_missing, "more_rung_sync_than_vid_sync", ra
    aligned_r_sync, aligned_v_sync, dp_score, trace = align_pulses_DP(rung_sync, vid_sync)
    offset, aligned_r_sync, aligned_v_sync = remove_leading_gaps(aligned_r_sync, aligned_v_sync)
    sync_missing = [i for i, x in enumerate(aligned_v_sync) if x == -1]
    min_diff = sum([abs(aligned_r_sync[i] - aligned_v_sync[i]) for i in range(len(aligned_r_sync))])
    aligned_video_sync = vid_sync[offset: offset+len(aligned_r_sync)-len(sync_missing)]
    if sync_missing:
        print(f"video sync missing at {sync_missing}, fixing it. Fixed alignment (rung sync followed by video sync):")
        for idx in sync_missing:
            aligned_video_sync.insert(idx, (sm_error_code, -3)) # (-33, -3) is a filter sync pulse
        print(aligned_r_sync)
        print(aligned_v_sync)
    aligned_rung_sync = rung_sync[:len(aligned_video_sync)]
    if min_diff > 200 or (len(aligned_rung_sync) != len(aligned_v_sync)):
        print(f"The error in sync is too great: {min_diff}, giving up. Here is {camera} sync:")
        print(vid_sync)
        print("aligned vid sync")
        print(aligned_v_sync)
        print("here is rung sync")
        print(rung_sync)
        print("aligned rung sync")
        print(aligned_r_sync)
        return sync_missing, "sync_error_too_great", ra
    # normal, proceed to aligning
    sync_mat = np.array([aligned_rung_sync, aligned_video_sync], dtype=object).T
    sample_count_sync, pulse_length_sync = sync_mat
    for i in range(len(sample_count_sync) - 1):
        if sample_count_sync[i][1] != sm_error_code and sample_count_sync[i+1][1] != sm_error_code:
            sync_sample_start, sync_frame_start = sample_count_sync[i]
            sync_sample_end, sync_frame_end = sample_count_sync[i+1]
            sync_frame_start = sync_frame_start - frame_idx_start
            sync_frame_end = sync_frame_end - frame_idx_start
            f_dicts = [] # for temperory purpose
            frame_ts_start = float(ts_df[sync_frame_start][0])
            frame_sync_pulse_delay = float(ts_df[sync_frame_start][3])
            if frame_sync_pulse_delay == -1:
                last_sync_signal = frame_ts_start
            else:
                last_sync_signal = frame_ts_start - frame_sync_pulse_delay
            for f_idx in range(sync_frame_start, sync_frame_end):
                frame_timestamp = float(ts_df[f_idx][0])
                f_dicts.append({
                    "global_frame_idx" : f_idx + frame_idx_start,
                    "f_ts" : frame_timestamp,
                    "f_elapsed_time" : frame_timestamp - last_sync_signal
                })
            cur_f = 0
            for s_idx in range(sync_sample_start, sync_sample_end):
                # reach last frame in this sync pulse cycle
                if cur_f == len(f_dicts) - 1:
                    ra[s_idx:sync_sample_end][f'frame_{camera}'] = f_dicts[-1]["global_frame_idx"]
                    ra[s_idx:sync_sample_end][f'frame_timestamp_{camera}'] = f_dicts[-1]["f_ts"]
                    break
                # not in the last frame
                sample_elapsed_time = ra[s_idx]['timestamp'] - ra[sync_sample_start]['timestamp']
                dist_to_cur_frame = abs(f_dicts[cur_f]["f_elapsed_time"] - sample_elapsed_time)
                dist_to_nxt_frame = abs(f_dicts[cur_f+1]["f_elapsed_time"] - sample_elapsed_time)
                if dist_to_cur_frame > dist_to_nxt_frame:
                    cur_f += 1
                ra[s_idx][f'frame_{camera}'] = f_dicts[cur_f]["global_frame_idx"]
                ra[s_idx][f'frame_timestamp_{camera}'] = f_dicts[cur_f]["f_ts"]
    return sync_missing, "good", ra

def get_frame_completion(video_timestamp_files, fps):
    assert len(video_timestamp_files) > 1, "Error: The list: video_timestamp_files must contain at least two files."
    try:
        # Open the first timestamp file and read the first row
        with open(video_timestamp_files[0], mode='r') as f:
            reader = csv.reader(f)
            col_names = next(reader)  # Read column names
            first_row = next(reader)  # Read the first row of data
        start_ts, sync_status, start_frame_count, frame_sync_pulse_delay = first_row
        # Open the last timestamp file and read the last row
        with open(video_timestamp_files[-1], mode='r') as file:
            reader = csv.reader(file)
            last_row = deque(reader, maxlen=1)[0]  # Get the last row
        end_ts, sync_status, end_frame_count, frame_sync_pulse_delay = last_row
    except FileNotFoundError as e:
        print(f"Error: File not found - {e}")
        return None
    except IOError as e:
        print(f"Error: I/O error occurred - {e}")
        return None
    except Exception as e:
        print(f"An unexpected error occurred: {e}")
        return None
    # Convert timestamps and frame counts
    try:
        start_ts = float(start_ts)
        end_ts = float(end_ts)
        start_frame_count = int(start_frame_count)
        end_frame_count = int(end_frame_count)
    except ValueError:
        print(f"Error: the first and/or last row the video timestamp is not expected, they are")
        print(first_row)
        print(last_row)
        return None
    frames_taken = end_frame_count - start_frame_count
    frames_expected = round((end_ts - start_ts) * fps)
    return frames_expected, frames_taken

# for aligning ecube files to touches
def find_ecube_files(touch_start, ecube_digital_loc,
                     ecube_file_duration = 5, # minutes
                     touch_file_duration = 30, # minutes
                     touch_buffer = 1 # minutes, to buffer for clock difference between ecube and ladder-pi,
                    ):
    search_start = touch_start - timedelta(minutes=touch_buffer)
    search_end = search_start + timedelta(minutes=touch_file_duration + touch_buffer)
    ecube_files = os.listdir(ecube_digital_loc)
    ecube_files = [f for f in ecube_files if f.startswith("DigitalPanel") and f.endswith(".bin")]
    matching_files = []
    for filename in ecube_files:
        # Example filename: DigitalPanel_10_Channels_bool_masked_uint64_2025-04-26_23-05-17.bin
        parts = filename.split("_")
        date_str = "_".join(parts[-2:]).replace(".bin", "")
        ecube_start = datetime.strptime(date_str, "%Y-%m-%d_%H-%M-%S")
        ecube_end = ecube_start + timedelta(minutes=ecube_file_duration)
        # Check if ecube file overlaps with touch_digital time window
        if not (ecube_end < search_start or ecube_start > search_end):
            matching_files.append(f"{ecube_digital_loc}/{filename}")
    matching_files = sorted(matching_files)
    print(matching_files)
    return matching_files

def find_ranges_ecube_np(arr):
    arr = np.asarray(arr)
    diffs = np.diff(arr.astype(int))
    start_idxs = np.where(diffs == 1)[0] + 1
    stop_idxs = np.where(diffs == -1)[0]
    # Handle if signal starts high
    if arr[0] == 1:
        start_idxs = np.insert(start_idxs, 0, 0)
    # Handle if signal ends high
    if arr[-1] == 1:
        stop_idxs = np.append(stop_idxs, len(arr) - 1)
    return np.stack((start_idxs, stop_idxs), axis=1)

def get_ecube_sync(ecbue_files, sync_pulse_channel = 3):
    sync_signal = []
    all_file_lengths = []
    for df in ecbue_files:
        t, dr = ntk.load_digital_binary_allchannels(df)
        signal = dr[sync_pulse_channel]
        sync_signal.append(signal)
        all_file_lengths.append(len(signal))
    sync_signal = np.concatenate(sync_signal)
    all_file_lengths = np.array(all_file_lengths)
    file_starts = np.cumsum(np.insert(all_file_lengths, 0, 0))[:-1]
    sync_start_stop = find_ranges_ecube_np(sync_signal)
    ecube_sync = [(start, round((stop - start) / fs * 2) / 2) for start, stop in sync_start_stop]
    return ecube_sync, file_starts

def align_to_ecube(rungTouch_arr, ecube_files, ecube_sync_channel):
    sync_missing, sm_error_code = -51, -33
    rung_sync = get_sync_start_duration(rungTouch_arr, 1000, sync_col=2)
    ecube_sync, file_starts = get_ecube_sync(ecube_files, sync_pulse_channel = ecube_sync_channel)
    if len(rung_sync) > len(ecube_sync):
        print(f'''I assume len(rung_sync) < len(ecube_sync), but
            got {len(rung_sync)} and {len(ecube_sync)}, failed''')
        return sync_missing, "more_rung_sync_than_vid_sync", rungTouch_arr

    aligned_r_sync, aligned_e_sync, dp_score, trace = align_pulses_DP(rung_sync, ecube_sync)
    offset, aligned_r_sync, aligned_e_sync = remove_leading_gaps(aligned_r_sync, aligned_e_sync)

    sync_missing = [i for i, x in enumerate(aligned_e_sync) if x == -1]
    # min_diff measure the error of the optimal DP alignment solution
    min_diff = sum([abs(aligned_r_sync[i] - aligned_e_sync[i]) for i in range(len(aligned_r_sync))])
    aligned_ecube_sync = ecube_sync[offset: offset+len(aligned_r_sync)-len(sync_missing)]
    
    if sync_missing:
        print(f"ecube sync missing at {sync_missing}, fixing it. Fixed alignment (rung sync followed by video sync):")
        for idx in sync_missing:
            aligned_ecube_sync.insert(idx, (sm_error_code, -3)) # (-33, -3) is a placeholder sync pulse
        print(aligned_r_sync)
        print(aligned_e_sync)

    if min_diff > 200 or (len(aligned_r_sync) != len(aligned_ecube_sync)):
        print(f"The error in sync is too great: {min_diff}, giving up. Here is ecube sync:")
        print(ecube_sync)
        print("aligned vid sync")
        print(aligned_e_sync)
        print("here is rung sync")
        print(rung_sync)
        print("aligned rung sync")
        print(aligned_e_sync)
        return sync_missing, "sync_error_too_great", rungTouch_arr

    # alignment of the sync pulse is good, adding it to rungTouch_arr
    rung_sync_idx = np.array([x[0] for x in rung_sync])
    ecube_sync_idx = np.array([x[0] for x in aligned_ecube_sync])
    n_rung_samples = rungTouch_arr.shape[0]
    
    rung_ecube_samples = np.zeros(n_rung_samples)
    
    # --- Between sync points: interpolate ---
    for i in range(len(rung_sync_idx) - 1):
        start_idx = rung_sync_idx[i]
        end_idx = rung_sync_idx[i + 1]
        ecube_start = ecube_sync_idx[i]
        ecube_end = ecube_sync_idx[i + 1]
        
        num_steps = end_idx - start_idx
        rung_ecube_samples[start_idx:end_idx] = np.linspace(ecube_start, ecube_end, num_steps, endpoint=False)
    
    extrapolate_slope = fs/rung_sampling_Hz  # ecube samples per rung sample
    # --- After the last sync point: extrapolate ---
    final_rung = rung_sync_idx[-1]
    final_ecube = ecube_sync_idx[-1]
    n_after = n_rung_samples - final_rung
    rung_ecube_samples[final_rung:] = final_ecube + extrapolate_slope * np.arange(n_after)
    
    # --- Before the first sync point: extrapolate ---
    first_rung = rung_sync_idx[0]
    first_ecube = ecube_sync_idx[0]
    rung_ecube_samples[:first_rung] = first_ecube - extrapolate_slope * np.arange(first_rung, 0, -1)

    rung_ecube_samples = np.round(rung_ecube_samples).astype(int)

    file_indices = np.searchsorted(file_starts, rung_ecube_samples, side='right') - 1
    local_sample_indices = rung_ecube_samples - file_starts[file_indices]
    rungTouch_arr['ecube_file_idx'] = file_indices
    rungTouch_arr['ecube_local_sample_idx'] = local_sample_indices
    return sync_missing, "good", rungTouch_arr
