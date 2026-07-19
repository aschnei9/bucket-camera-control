import pickle
import numpy as np
import pandas as pd
from datetime import datetime
from datetime import timedelta
from pathlib import Path
import glob
import re
import cv2
import matplotlib.pyplot as plt
from matplotlib import rcParams
rcParams["font.family"] = "Arial"
rcParams["pdf.fonttype"] = 42      # Ensures text is saved as real characters
rcParams["ps.fonttype"] = 42
rcParams["svg.fonttype"] = "none"  # Keep SVG text selectable

STATE_MAP = { 1: "Wake", 2: "NREM", 3: "REM" }

def extract_sleep_score_datetime(path):
    name = Path(path).name
    dt_str = name.split('_')[-1]  # "20250529T073432-08.npy"
    dt_str = dt_str.split("-")[0]
    return datetime.strptime(dt_str, "%Y%m%dT%H%M%S")

def load_sleep_file(sleep_score_file):
    start_time = extract_sleep_score_datetime(sleep_score_file)
    states = np.load(sleep_score_file, allow_pickle=True)
    times = [start_time + timedelta(seconds=4 * i) for i in range(len(states))]
    df = pd.DataFrame({
        "time": times,
        "state_code": states.astype(int),
    })
    df["state"] = df["state_code"].map(STATE_MAP)
    return df

def build_sleep_timeline(animal):
    files = glob.glob(f"/media/HlabShare/Sleep_Scoring/{animal}/block4hr{animal}*/*SleepStates_*.npy")
    if len(files) == 0:
        raise Exception(f"I didn't find any sleep scoring files for {animal}: {files}")
    dfs = [load_sleep_file(f) for f in sorted(files)]
    sleep_df = pd.concat(dfs).sort_values("time").reset_index(drop=True)
    return sleep_df

def query_sleep_states(sleep_df, t_start, t_end):
    return sleep_df[
        (sleep_df["time"] >= t_start) &
        (sleep_df["time"] < t_end)
    ]

def dominant_state(sleep_df, t_start, t_end):
    states = query_sleep_states(sleep_df, t_start, t_end)
    if len(states) == 0:
        return None
    return states["state"].value_counts().idxmax()

def state_fraction(sleep_df, t_start, t_end):
    states = query_sleep_states(sleep_df, t_start, t_end)
    out_series = states["state"].value_counts(normalize=True)
    desired_order = ["Wake", "NREM", "REM"]
    # Reindex with fill value 0 for missing states
    out_series = out_series.reindex(desired_order, fill_value=0)
    # Add "_prop" suffix to all index labels
    out_series = out_series.rename(lambda x: f"{x}_prop")
    return out_series


'''
Dealing with movement state now. Animal movements were extracted from videos using deeplabcut (DLC)
'''
def quick_clean_movement_trace(movement_trace, max_value=48):
    """
    Replace NaN and overly fast values with reasonable estimates on both ends
    """
    trace = np.asarray(movement_trace, dtype=np.float64).copy()
    
    # Step 1: Find valid data
    valid_mask = ~np.isnan(trace) & ~np.isinf(trace) & (np.abs(trace) <= max_value)
    valid_indices = np.where(valid_mask)[0]
    
    if len(valid_indices) == 0:
        print("no valid DLC data, give up and return zeros")
        return np.zeros_like(trace)
    if len(valid_indices) == len(trace):
        return trace # all valid data
    
    valid_mean = np.mean(trace[valid_mask])
    indices = np.arange(len(trace))
    
    # Step 2: Handle edges, start and end
    if not valid_mask[0]:
        first_valid = valid_indices[0] if len(valid_indices) > 0 else 0
        trace[:first_valid] = valid_mean
    if not valid_mask[-1]:
        last_valid = valid_indices[-1] if len(valid_indices) > 0 else len(trace)-1
        trace[last_valid+1:] = valid_mean
    
    # Step 3: Interpolate middle values
    valid_mask = ~np.isnan(trace) & ~np.isinf(trace) & (np.abs(trace) <= max_value)
    valid_indices = np.where(valid_mask)[0]
    
    if len(valid_indices) >= 2: # Linear interpolation
        trace = np.interp(indices, valid_indices, trace[valid_indices])
    # Final check - replace any remaining issues with mean
    problem_mask = np.isnan(trace) | np.isinf(trace) | (np.abs(trace) > max_value)
    if np.any(problem_mask):
        trace[problem_mask] = valid_mean
    return trace

def extract_movement_datetime_range(filename):
    """Extract start (and optionally end) datetime from filename.

    Handles two formats:
    - RCC00036_hlab_e3v819e-20250513T085305-092851DLC... (start-end)
    - RCC00052_bucket_e3v810a-20250801T233332DLC...      (start only)
    """
    match = re.search(r'(\d{8})T(\d{6})-(\d{6})', filename)
    if match:
        date_str, start_str, end_str = match.groups()
        start_dt = datetime.strptime(date_str + start_str, '%Y%m%d%H%M%S')
        end_dt = datetime.strptime(date_str + end_str, '%Y%m%d%H%M%S')
        if end_dt < start_dt:
            end_dt += timedelta(days=1)
        return start_dt, end_dt

    match = re.search(r'(\d{8})T(\d{6})', filename)
    if match:
        date_str, start_str = match.groups()
        start_dt = datetime.strptime(date_str + start_str, '%Y%m%d%H%M%S')
        return start_dt, None

    print(f"ERROR: I cannot find timestamp from {filename}")
    return None, None

def load_movement_trace(full_movement_trace_npy, max_pixel_change_per_sec=720, trunk_sec = 10, verbose = 0):
    '''
    max_pixel_change_per_sec = 720 is based on the assumption that the fastest mouse cross the cage from one end to the other in 1 second.
    In hlab cages, the length of the cage is about 720 pixels.
    
    full_movement_trace_npy looks like this:
    RCC00045_bucket_e3v810a-20250617T033011-043012DLC_resnet50_bucket_frame_labellingJul15shuffle1_1030000_full_movement_trace.npy
    '''
    start_time, end_time = extract_movement_datetime_range(full_movement_trace_npy)
    movement_trace = np.load(full_movement_trace_npy)
    
    if end_time:
        total_seconds = (end_time - start_time).total_seconds()
        fps = round(len(movement_trace) / total_seconds)
    else:
        fps = 15 # default frame rate
        total_seconds = round(len(movement_trace) / fps)

    if verbose:
        print(start_time, end_time, total_seconds, movement_trace.shape)
    
    # movement
    max_pixel_change_per_frame = max_pixel_change_per_sec / fps
    clean_move_trc = quick_clean_movement_trace(movement_trace, max_pixel_change_per_frame)

    # Trunking
    frames_per_trunk = int(trunk_sec * fps)
    n_trunks = len(clean_move_trc) // frames_per_trunk
    
    # Reshape and sum
    truncated = clean_move_trc[:n_trunks * frames_per_trunk]
    reshaped = truncated.reshape(n_trunks, frames_per_trunk)
    trunk_sums = reshaped.sum(axis=1)
    
    return pd.DataFrame({
        'time': [start_time + timedelta(seconds=i * trunk_sec) for i in range(n_trunks)], # the times array
        'num_pixel_travelled': trunk_sums
    })

def build_movement_timeline(animal, trunk_sec=10):
    files = glob.glob(f"/media/ris/Active/jimmy/sleep_scoring/{animal}/{animal}*/*_full_movement_trace.npy") + glob.glob(f"/media/bs007r/jimmy_DLC_output/{animal}/{animal}*/*_full_movement_trace.npy")
    if len(files) == 0:
        raise Exception(f"I didn't find any movement trace files for {animal}: {files}")
    else:
        print(f"Building movement trace for {animal} with {trunk_sec}s trunks")
    dfs = [load_movement_trace(f, trunk_sec=trunk_sec) for f in sorted(files)]
    movement_df = pd.concat(dfs).sort_values("time").reset_index(drop=True)
    return movement_df


'''
Working on SWA (slow wave activity) quantified by delta power
'''
from scipy.signal import spectrogram
LFP_extraction_fs = 500

def extract_datetime(path): # also used widely in generate_baseline_d2
    name = Path(path).name
    dt_str = name.split('_')[1] + '_' + name.split('_')[2]  # "2025-07-19_01-07-27"
    return datetime.strptime(dt_str, "%Y-%m-%d_%H-%M-%S")

def delta_power_per_window(lfp, fs=LFP_extraction_fs, window_sec=4, verbose=1):
    nperseg = fs * window_sec  # 800 samples
    # default: n_freqs = nperseg // 2 + 1
    freqs, times, Sxx = spectrogram(lfp, fs=fs, nperseg=nperseg, noverlap=0, window='hann', scaling='density', mode='psd')
    delta_mask = (freqs >= 0.5) & (freqs <= 4.0)
    delta_power = np.trapz(Sxx[delta_mask, :], freqs[delta_mask], axis=0)
    return delta_power
    # # Don't use total power for normalization => if you do so, nothing will show up
    # total_power = np.trapz(Sxx, freqs, axis=0) # total power per window
    # delta_power_rel = delta_power / total_power
    # return delta_power_rel  # shape: (n_windows,)

def delta_power_per_window_wrapper(LFP_path, fs=LFP_extraction_fs, window_sec=4, verbose=1):
    lfp_data = np.load(LFP_path)
    if verbose:
        print(f"Got LFP data of shape {lfp_data.shape} (should have 3 channel * 4 hours)")

    n_channels = 1 # lfp_data.shape[0]
    delta_pw_ch = [ # pw: power
        delta_power_per_window(lfp_data[ch], fs=fs, window_sec=window_sec, verbose=verbose)
        for ch in range(n_channels)
    ]
    delta_pw_ch = np.stack(delta_pw_ch, axis=0) # shape (n_channels, n_windows)
    n_windows = delta_pw_ch.shape[1]
    SWA = np.median(delta_pw_ch, axis=0) # shape: (n_windows,)
    
    start_time = extract_datetime(LFP_path)
    times = [start_time + timedelta(seconds=i * window_sec) for i in range(n_windows)]
    
    return pd.DataFrame({'time': times, 'delta_power_norm': SWA})

def build_delta_power_timeline(animal, verbose=1):
    '''
    Not used. To make things faster, I wrote a build_delta_power_timeline_onlyDF()
    to work on only the LFP extraction that are relavant
    '''
    files = glob.glob(f"/media/HlabShare/Sleep_Scoring/{animal}/block_4hr/{animal}_*/*/probe1/co/H_*lfp_group0.npy")
    if len(files) == 0:
        raise Exception(f"I didn't find any LFP extraction files for {animal}: {files}")
    dfs = [delta_power_per_window_wrapper(f, verbose=verbose) for f in sorted(files)]
    delta_pw_df = pd.concat(dfs).sort_values("time").reset_index(drop=True)
    return delta_pw_df
