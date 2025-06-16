import neuraltoolkit as ntk
import numpy as np
import matplotlib.pyplot as plt
import glob
import random
import pickle
import os
import datetime
import re
from pathlib import Path
fs = 25000

def extract_timestamp(filename):
    """Extract datetime object from a base filename like *_2025-05-01_07-48-22.bin"""
    basename = os.path.basename(filename)  # Ensure only the file name is used
    match = re.search(r"(\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2})", basename)
    if match:
        return datetime.datetime.strptime(match.group(1), "%Y-%m-%d_%H-%M-%S")
    return None

def bin_file_start(bin_file):
    with open(bin_file, 'rb') as f:
        headstg_ecube_time = np.frombuffer(f.read(8), dtype=np.uint64, count=1)[0]
        ecube_start_time = datetime.datetime.fromtimestamp(headstg_ecube_time / 1e9)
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
    return None, None

def cse_helper(digi_file, sample_idx, max_file = 300 * fs):
    last_file, headstg_file, sample_offset = find_closest_headstages_file(digi_file)
    sample_offset = int(sample_offset)
    if sample_idx > sample_offset:
        return headstg_file, sample_idx - sample_offset
    else:
        return last_file, max_file - (sample_offset - sample_idx)

def get_crosses_start_end(rungTouch_obj):
    cross_start_stop = []
    with open(rungTouch_obj, 'rb') as f:
        obj = pickle.load(f)
    ecube_files = [x.replace("RCC00035_record", "RCC00025") for x in obj["ecube_files"]]
    for cd in obj["valid_crosses"]:
        s_headstg_file, s_idx = cse_helper(ecube_files[cd["start_ecube_file_idx"]], cd["start_ecube_sample_idx"])
        e_headstg_file, e_idx = cse_helper(ecube_files[cd["end_ecube_file_idx"]], cd["end_ecube_sample_idx"])
        info = (s_headstg_file, s_idx, e_headstg_file, e_idx)
        cross_start_stop.append(info)
    return cross_start_stop