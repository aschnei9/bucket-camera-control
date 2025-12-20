import neuraltoolkit as ntk
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from matplotlib import rcParams
rcParams["font.family"] = "Arial"
rcParams["pdf.fonttype"] = 42      # Ensures text is saved as real characters
rcParams["ps.fonttype"] = 42
rcParams["svg.fonttype"] = "none"  # Keep SVG text selectable

import glob
import random
import pickle
import os
from datetime import datetime, timedelta
import re
from pathlib import Path
fs = 25000
rung_sampling_Hz = 1000

def extract_timestamp(filename):
    """Extract datetime object from a base filename like *_2025-05-01_07-48-22.bin"""
    basename = os.path.basename(filename)  # Ensure only the file name is used
    match = re.search(r"(\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2})", basename)
    if match:
        return datetime.strptime(match.group(1), "%Y-%m-%d_%H-%M-%S")
    return None

def bin_file_start(bin_file):
    with open(bin_file, 'rb') as f:
        headstg_ecube_time = np.frombuffer(f.read(8), dtype=np.uint64, count=1)[0]
        ecube_start_time = datetime.fromtimestamp(headstg_ecube_time / 1e9)
    return ecube_start_time

def find_closest_headstages_file(digitalpanel_path, max_diff_seconds=30, verbose = False):
    base_dir = Path(digitalpanel_path).parent
    digital_time = extract_timestamp(digitalpanel_path)  # Now safe
    with open(digitalpanel_path, 'rb') as f:
        digital_ecube_time = np.frombuffer(f.read(8), dtype=np.uint64, count=1)[0]
    if digital_time is None:
        raise ValueError("Could not extract timestamp from DigitalPanel file.")

    headstage_files = np.sort(list(base_dir.glob("Headstages*.bin")))
    if verbose: print("First 5 headstage file:", headstage_files)

    for i, f in enumerate(headstage_files):
        head_time = extract_timestamp(f.name)
        if head_time:
            diff = abs((head_time - digital_time).total_seconds())
            if diff <= max_diff_seconds:
                if verbose: print("Matched file:", f.name)
                with open(f, 'rb') as headstg:
                    headstg_ecube_time = np.frombuffer(headstg.read(8), dtype=np.uint64, count=1)[0]
                num_samples_offset = (np.int64(headstg_ecube_time) - np.int64(digital_ecube_time)) * fs / 1e9
                last_file = str(headstage_files[i-1])
                return last_file, str(f), num_samples_offset

    print("No matching Headstages file found within", max_diff_seconds, "seconds.")
    return None, None, None

def cse_helper(digi_file, sample_idx, max_file = 300 * fs): # cse: cross start, end
    last_file, headstg_file, sample_offset = find_closest_headstages_file(digi_file)
    sample_offset = int(sample_offset)
    if sample_idx > sample_offset:
        return headstg_file, sample_idx - sample_offset
    else:
        return last_file, max_file - (sample_offset - sample_idx)

def load_and_parse(obj):
    ecube_files = obj["ecube_files"]
    cross_start_stop = []
    for i, cd in enumerate(obj["valid_crosses"]):
        s_digital_file = ecube_files[cd["start_ecube_file_idx"]]
        e_digital_file = ecube_files[cd["end_ecube_file_idx"]]
        try:
            s_headstg_file, s_idx = cse_helper(s_digital_file, cd["start_ecube_sample_idx"])
            e_headstg_file, e_idx = cse_helper(e_digital_file, cd["end_ecube_sample_idx"])
            cross_start_stop.append((s_headstg_file, s_idx, e_headstg_file, e_idx))
        except Exception as e:
            print(f"Skipping cross #{i} due to cse_helper error: {e}")
            cross_start_stop.append((e, -1, e, -1))
    return cross_start_stop

def get_crosses_start_end(rungTouch_obj_file, animal, update_file_loc = True):
    with open(rungTouch_obj_file, 'rb') as f:
        rungTouch_obj = pickle.load(f)

    if "ecube_files" not in rungTouch_obj:
        print(f"No ecube file associated with {rungTouch_obj_file}, skipping")
        return []

    ecube_files = rungTouch_obj["ecube_files"]
    # Trying to resolve the ecube files in backup locations: replace third-level directory with animal name.
    def replace_third_dir(path, new_third_dir):
        parts = path.split(os.sep)
        if len(parts) > 3:
            parts[3] = new_third_dir
            return os.sep.join(parts)
        return path  # fallback
    
    if update_file_loc:
        updated_files = [replace_third_dir(f, animal) for f in ecube_files]
        if updated_files != ecube_files:
            print(f"Updated file paths using animal name: {animal}")
            rungTouch_obj["ecube_files"] = updated_files
            with open(rungTouch_obj_file, "wb") as f:
                pickle.dump(rungTouch_obj, f)
    return load_and_parse(rungTouch_obj)

def cse_helper_cached(file_start_df, digi_file, digit_sample_idx, max_file=300 * fs):
    digi_short = Path(digi_file).name
    for i, row in file_start_df.iterrows():
        row_digi = Path(row["digital_file"]).name
        if row_digi == digi_short:
            sample_offset = int((row["headstg_start_time"] - row["digital_start_time"]) / 1e9 * fs)
            if sample_offset < 0:
                # headstage file often lags behind the digital file, sample_offset should be positive most of the time
                print(f"Warning: Headstage file {row['headstg_file']} starts before {row['digital_file']}, unusual")
            offset_idx = int(digit_sample_idx) - sample_offset # pretty sure minus is correct, digit_sample_idx + sample_offset is wrong
            if offset_idx < 0:
                if i > 0:
                    r = file_start_df.iloc[i-1]
                    return r["headstg_file"], r["headstg_start_time"], max_file + offset_idx
                else:
                    raise ValueError("No earlier headstage file found.")
            elif offset_idx > max_file:
                if i + 1 < len(file_start_df):
                    r = file_start_df.iloc[i+1]
                    return r["headstg_file"], r["headstg_start_time"], offset_idx - max_file
                else:
                    raise ValueError("No later headstage file found.")
            else:
                return row["headstg_file"], row["headstg_start_time"], offset_idx
    print(f"No matching digital file found in cache for: {digi_short}")
    return None, None, None

def get_crosses_start_end_cached(rungTouch_obj_file, animal, cached_ecube_file_start_time):
    '''
    return a list that has the same length as rungTouch_obj["valid_crosses"]
    Each element is either an
        1. error_row, or
        2. (cross_start_headstage_filepath, cross_start_headstage_file_timestamp, sample_index_in_cross_start_headstage_file,
            cross_end_headstage_filepath, cross_end_headstage_file_timestamp, sample_index_in_cross_end_headstage_file).
        Note: the file_timestamps are ecube time, which is around 1970s.
    '''
    error_row = (None, None, -1, None, None, -1)
    
    with open(rungTouch_obj_file, 'rb') as f:
        rungTouch_obj = pickle.load(f)
        
    if "ecube_files" not in rungTouch_obj:
        print(f"No ecube file associated with {rungTouch_obj_file}, skipping")
        return [error_row for i in range(len(rungTouch_obj["valid_crosses"]))]

    ecube_files = rungTouch_obj["ecube_files"]
    matched_file_start_time = pd.read_csv(cached_ecube_file_start_time)
    # digital_start_time is some time around 1970, not the correct wall time
    matched_file_start_time["digital_walltime"] = [extract_timestamp(x) for x in matched_file_start_time["digital_file"]]

    # Select files 15 mins before to 45 mins after the session start
    t_start = rungTouch_obj["start_date_time"] - pd.Timedelta(minutes=15)
    t_end = rungTouch_obj["start_date_time"] + pd.Timedelta(minutes=45)
  
    file_start_df = matched_file_start_time[
        (matched_file_start_time["digital_walltime"] >= t_start) &
        (matched_file_start_time["digital_walltime"] <= t_end)
    ].reset_index(drop=True)

    if file_start_df.shape[0] < 5:
        print(f"Warning: the matched_file_start_time has {file_start_df.shape[0]} row.")

    cross_start_stop = []
    for i, cd in enumerate(rungTouch_obj["valid_crosses"]):
        s_digital_file = ecube_files[cd["start_ecube_file_idx"]]
        e_digital_file = ecube_files[cd["end_ecube_file_idx"]]
        try:
            s_headstg_file, s_headstg_start_time, s_idx = cse_helper_cached(file_start_df, s_digital_file, cd["start_ecube_sample_idx"])
            e_headstg_file, e_headstg_start_time, e_idx = cse_helper_cached(file_start_df, e_digital_file, cd["end_ecube_sample_idx"])
            if s_headstg_file and s_idx and e_headstg_file and e_idx:
                cross_start_stop.append((s_headstg_file, datetime.fromtimestamp(s_headstg_start_time / 1e9), s_idx,
                                         e_headstg_file, datetime.fromtimestamp(e_headstg_start_time / 1e9), e_idx))
            else:
                print(f"Skipping cross #{i}, because s_headstg_file / e_headstg_file is none")
                cross_start_stop.append(error_row)
        except Exception as e: # this shouldn't happen
            print(f"ERROR!!! cross #{i} failed when doing cse_helper_cached(): {e}")
            cross_start_stop.append(error_row)
    return cross_start_stop

def locate_sorted_neuron_obj(ecube_headstage_file, probenum = 0,
                             sorting_thsd = 5, block_hr = 4, # how long is the sorting block? 4hr, 12hr, ect.?
                             sorted_data = "neurons_group0.npy" # look for sorted data that ends in this postfix
                             ):
    restart = Path(ecube_headstage_file).parent.name
    animal = restart.split("_")[0]
    # Compute the 4-hour interval label
    seconds_passed = (extract_timestamp(ecube_headstage_file) - extract_timestamp(restart)).total_seconds()
    start_hour = int( (seconds_passed / 3600) // block_hr) * block_hr
    interval = f"{start_hour}_{start_hour + block_hr}"
    # Find the sorted neurons_group0.npy file! Example: /media/HlabShare/Clustering_Data/RCC00041/block_4hr/RCC00041_L1_W2_2025-05-14_20-21-35_thsd_4.5/32_36/probe1/co/H_2025-05-16_04-21-38_2025-05-16_08-16-38_neurons_group0.npy
    f_str = f"/media/HlabShare/Clustering_Data/{animal}/block_{block_hr}hr/{restart}_thsd_{sorting_thsd}/{interval}/probe{probenum+1}/co/*{sorted_data}"
    matched = glob.glob(f_str)
    if len(matched) != 1:
        print(f"Error: I searched for {f_str}, but got {len(matched)} matched files, should have exactly 1.")
        return None
    else:
        return matched[0]

def locate_sorted_neurons(ecube_headstage_file, in_file_sample_idx,
                          ecube_headstage_start_time = None,
                          probenum = 0, verbose = 0, sorting_thsd = 5,
                          neuron_quality_thsd = 2, # only include neuron quality 1,2
                          block_hr = 4, # how long is the sorting block? 4hr, 12hr, ect.?
                          sorted_data = "neurons_group0.npy", # look for sorted data that ends in this postfix
                          cache_dict = {}
                         ):
    '''  
    Obtaining the appropriate neurons_group0.npy file from ecube_headstage_file.
    Also returns the appropriate location of the spikes in the neurons_group0.npy file

    Parameters:
    -----------
    See function definition
    
    Returns:
    --------
    neurons: a list of sorted neuron objects
    neurons_group0_file
    neurons_group0_seconds: the query location is at n seconds after the start of the neurons_group0.npy object
    '''
    empty_dict = {"sorted_neuron_filename" : None, "query_timestamp" : -1, "sorted_neuron_start" : -1, "sorted_neuron_object" : None}
    
    if "sorted_neuron_filename" not in cache_dict:
        cache_dict = empty_dict
    
    neurons_group0_file = locate_sorted_neuron_obj(ecube_headstage_file, probenum, sorting_thsd, block_hr, sorted_data)
    if not neurons_group0_file:
        return empty_dict
    short_file = Path(neurons_group0_file).name
    
    if neurons_group0_file == cache_dict["sorted_neuron_filename"]:
        if verbose:
            print(f"Recycling sorted neuron file {short_file}")
        neurons = cache_dict["sorted_neuron_object"]
        block_start = cache_dict["sorted_neuron_start"]
    else:
        all_neurons = np.load(neurons_group0_file, allow_pickle=True)
        neurons = [n for n in all_neurons if n.quality <= neuron_quality_thsd]
        block_start = datetime.fromtimestamp(all_neurons[0].estart_time / 1e9)
        cache_dict["sorted_neuron_filename"] = neurons_group0_file
        cache_dict["sorted_neuron_object"] = neurons
        cache_dict["sorted_neuron_start"] = block_start
        if verbose:
            print(f"Load in {len(all_neurons)} neurons from {short_file}, {len(neurons)} neurons has quality <= {neuron_quality_thsd}")

    if len(neurons) == 0:
        print(f"There is no neurons in {short_file}, skipping")
        cache_dict["query_timestamp"] = -1
        cache_dict["sorted_neuron_start"] = -1
        return cache_dict
    
    # providing ecube_headstage_start_time can reduce one file lookup, which is recommend for analyzing tens of thousands of crosses.
    if not ecube_headstage_start_time:
        ecube_headstage_start_time = bin_file_start(ecube_headstage_file)
    
    # The query location is at n seconds after the start of the neurons_group0.npy object
    ts = (ecube_headstage_start_time - block_start + timedelta(seconds=in_file_sample_idx / fs)).total_seconds()
    if verbose:
        print(f"Success! {Path(ecube_headstage_file).name} at sample {in_file_sample_idx} is => {ts} in {short_file}")
    cache_dict["query_timestamp"] = ts
    return cache_dict

def get_vanguard_touches(cd, min_touch_duration=80, sampling_rate=rung_sampling_Hz):
    """
    Identifies the earliest left and right forelimb touches (vanguard) during a forward crossing.

    Parameters:
    -----------
    cd : dict
        Rung touch object for a single cross
    min_touch_duration : int
        Minimum duration of a valid touch (in samples)
    sampling_rate : float
        Sampling rate of rung touch data (e.g., 1000 Hz)

    Returns:
    --------
    l_hand_touches : list of (raw_start_sample, ecube_timestamp_sec, rungNum)
    r_hand_touches : list of (raw_start_sample, ecube_timestamp_sec, rungNum)
    """
    ecube_start_sec = cd['sorted_neurons'][0]["start_in_sorted_obj"]
    l_hand_touches, r_hand_touches = [], []
    cur_rung = -1

    for side in ["A", "B"]:
        cur_rung = -1
        for rungNum, touches in enumerate(cd[f"unmixed_touch_0x5{side}"]):
            for touch in touches:
                start, end = touch # in touch_digital.csv sample index
                if (end - start) < min_touch_duration:
                    continue
                if rungNum <= cur_rung:
                    continue  # only advance forward on one side
                cur_rung = rungNum
                offset_sec = (start - cd["cross_start"]) / sampling_rate
                timestamp = ecube_start_sec + offset_sec
                touch_info = (start, timestamp, rungNum)
                if side == "A":
                    l_hand_touches.append(touch_info)
                elif side == "B":
                    r_hand_touches.append(touch_info)
                else:
                    raise ValueError(f"Unexpected side '{side}'; expected 'A' or 'B'")

    return l_hand_touches, r_hand_touches

'''
Below are the functions for neuron tracking.
Taken and modified from Kiran's code (the musclebeachtool track_blocks() gives a lot of repeative matching, e.g.: neuron 1 and neuron 2 in block 1 both tracked to neuron 1 in block2, which is obviously wrong).
'''
from scipy.optimize import linear_sum_assignment

def extract_waveform_matrix(neurons, maxqual):
    return np.asarray([
        np.append(np.mean(n.wf_b, axis=1), [int(n.peak_channel), int(n.clust_idx)])
        for n in neurons if int(n.quality) <= maxqual
    ]).T

def find_matching_pairs(wf_e, wf_b, ch_grp_size, corr_fact):
    dist_matrix = np.zeros((wf_b.shape[1], wf_e.shape[1]))
    for j in range(wf_b.shape[1]):
        for i in range(wf_e.shape[1]):
            ch_i = wf_e[-2, i]
            dist_matrix[j, i] = euclidean_distance_remove_metadata(
                wf_e[:, i], wf_b[:, j],
                np.arange(ch_i - (ch_i % ch_grp_size),
                          ch_i + (ch_grp_size - (ch_i % ch_grp_size))),
                corr_fact=corr_fact)
    row_ind, col_ind = linear_sum_assignment(dist_matrix)
    matched_distances = dist_matrix[row_ind, col_ind]
    return (row_ind, col_ind), matched_distances, dist_matrix

def match_clusters_and_plot(neurons1, neurons2, K, V, fl, fl_idx):
    plt.figure(fl_idx + 1, figsize=(20, 20))
    key_order = []
    for ind, (k, v) in enumerate(zip(K, V)):
        plt.subplot(int(np.ceil(np.sqrt(len(K)))),
                    int(np.ceil(np.sqrt(len(K)))), ind + 1)
        c1 = next(cell for cell in neurons1 if cell.clust_idx == int(k))
        c2 = next(cell for cell in neurons2 if cell.clust_idx == int(v))
        plt.plot(c1.waveform)
        plt.plot(c2.waveform, label=f"c {c1.peak_channel} {c2.peak_channel}\n"
                                     f"i {c1.clust_idx} {c2.clust_idx}\n"
                                     f"q {c1.quality} {c2.quality}")
        key_order.append([c1.clust_idx, c2.clust_idx, str(fl[fl_idx+1])])
        plt.legend(frameon=False, loc='best', prop={'size': 6, 'weight': 'bold'})
        plt.xticks([])
        plt.xlabel("")
    return key_order

def euclidean_distance_remove_metadata(row1, row2, ch, corr_fact):
    """
    Calculate distance between row1 and row2, only if correlation is high enough
    and if row2's peak channel is in the neighborhood of row1's.

    Parameters
    ----------
    row1, row2 : waveform vectors with appended [peak_channel, clust_idx]
    ch : list of valid channel indices (e.g., for spatial neighborhood)
    corr_fact : required minimum correlation to consider a match

    Returns
    -------
    float : Euclidean distance or large penalty value
    """
    waveform1 = row1[:-2]
    waveform2 = row2[:-2]
    peak_ch2 = int(row2[-2])
    if np.corrcoef(waveform1, waveform2)[0, 1] > corr_fact and (ch is None or peak_ch2 in ch):
        return np.linalg.norm(waveform1 - waveform2)
    else:
        return 1e8  # large penalty
    
def jimmy_track_blocks(fl, ch_grp_size=4, maxqual=3, corr_fact=0.95, max_dist = 300,
                       verbose=1, lsaveneuron=0, lsavefig=0):
    '''
    Match neurons between consecutive blocks using waveform similarity and
    Hungarian algorithm to avoid duplicate matches.
    '''

    if lsavefig:
        plt.rcParams.update({'font.size': 4})
        plt.rcParams['axes.spines.left'] = False
        plt.rcParams['axes.spines.right'] = False
        plt.rcParams['axes.spines.top'] = False
        plt.rcParams['axes.spines.bottom'] = False

    track_list = []
    if verbose > 1:
        print("File list ", fl)

    for fl_idx in range(len(fl) - 1):
        if verbose:
            print("Loading neurons and extracting waveform matrix")
        neurons1 = np.load(fl[fl_idx], allow_pickle=True)
        neurons2 = np.load(fl[fl_idx + 1], allow_pickle=True)
        wf_e = extract_waveform_matrix(neurons1, maxqual)
        wf_b = extract_waveform_matrix(neurons2, maxqual)

        (row_ind, col_ind), matched_distances, dist_matrix = find_matching_pairs(wf_e, wf_b, ch_grp_size, corr_fact)
        valid = matched_distances < max_dist
        
        # Only keep acceptable matches
        row_ind = row_ind[valid]
        col_ind = col_ind[valid]
        
        K = wf_e[-1, col_ind].astype(int)
        V = wf_b[-1, row_ind].astype(int)

        if verbose:
            print("Keys")
            print(K)
            print(V)

        track_list.append(K)
        track_list.append(V)
        key_order = match_clusters_and_plot(neurons1, neurons2, K, V, fl, fl_idx)
        for neuron in neurons1:
            for k in key_order:
                if int(neuron.clust_idx) == int(k[0]):
                    neuron.key = k
        if lsaveneuron:
            np.save(os.path.splitext(fl[fl_idx])[0] + "lss_withkeys.npy", neurons1)
        if lsavefig:
            plt.savefig(os.path.splitext(fl[fl_idx])[0] + "lss_withkeys.png", pad_inches=-1)

    if not lsavefig:
        plt.show()
    plt.clf()
    plt.close('all')
    return track_list
