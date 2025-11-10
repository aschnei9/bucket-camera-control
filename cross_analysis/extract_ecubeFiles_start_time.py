import pandas as pd
import numpy as np
import glob
import time
import os
import re
from datetime import datetime, timedelta

'''
This script extracts the ecube start time of the Headstages and DigitalPanel Files.

Why we want to do that?
Each mouse will generate thousands of ecube files over the course of 10 days.
We often need to access them multiple times to locate where an event happens in the sorted neurons_group0.npy file.

With 2 recordings and some sorting jobs going, we can access ~100 files in 10s.

With 2 recordings and no sorting jobs going, we can access 300-400 files in 10s.

Accessing thousands of files a handful of times is a huge burden to the synology / filesystem Input and Ouput stream.
To avoid crashing currrent recordings, this script will write necessary informataion into a csv. 
The alignment script only query that little csv, which is very efficient.
'''

headstg_prefix = "Headstages_128_Channels_int16_"
digital_prefix = "DigitalPanel_10_Channels_bool_masked_"

save_loc = "/media/HlabShare/jimmy_work/ecube_file_start_time"
os.makedirs(save_loc, exist_ok=True)

def extract_start_times(prefix, search_loc):
    files = sorted(glob.glob(f"{search_loc}/*/{prefix}*.bin"))
    print(f"Found {len(files)} files with prefix: {prefix}")
    rows = []
    i = 0
    total = len(files)
    while i < total:
        cycle_start = time.time()
        files_this_cycle = 0
        # Load phase: process for 10s
        while i < total and (time.time() - cycle_start) < 10:
            bin_file = files[i]
            try:
                with open(bin_file, 'rb') as f:
                    ecube_start_time = np.frombuffer(f.read(8), dtype=np.uint64, count=1)[0]
                rows.append([bin_file, ecube_start_time])
                files_this_cycle += 1
            except Exception as e:
                print(f"Could not read {bin_file}: {e}")
            i += 1
        # Sleep phase, reduce I/O load to the system
        print(f"[{time.strftime('%H:%M:%S')}] Processed {files_this_cycle} files in this 20s cycle. Sleeping 10s...")
        time.sleep(10)
    return pd.DataFrame(rows, columns=["filename", "start_time"])

def extract_timestamp(filename):
    """Extract datetime object from a base filename like *_2025-05-01_07-48-22.bin"""
    basename = os.path.basename(filename)  # Ensure only the file name is used
    match = re.search(r"(\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2})", basename)
    if match:
        return datetime.strptime(match.group(1), "%Y-%m-%d_%H-%M-%S")
    return None

def match_headstg_digital_greedy(df_head, df_digital, max_diff_seconds=60):
    # DO NOT USE "start_time" column. It's ecube time starting in 1970s (reset after every restart)
    df_head["start_datetime"] = [extract_timestamp(x) for x in df_head["filename"]]
    df_digital["start_datetime"] = [extract_timestamp(x) for x in df_digital["filename"]]
    unmatched_headstg = df_head.copy()
    matches = []
    for i, dig_row in df_digital.iterrows():
        dig_time = dig_row["start_datetime"]
        if unmatched_headstg.empty:
            break  # No more headstage files to match
        # Compute absolute time difference
        time_diffs = (unmatched_headstg["start_datetime"] - dig_time).abs()
        closest_idx = time_diffs.idxmin()
        closest_diff = time_diffs[closest_idx].total_seconds()
        if closest_diff <= max_diff_seconds:
            head_row = unmatched_headstg.loc[closest_idx]
            accurate_diff = (datetime.fromtimestamp(head_row["start_time"] / 1e9) - datetime.fromtimestamp(dig_row["start_time"] / 1e9)).total_seconds()
            matches.append({
                "digital_file": dig_row["filename"],
                "digital_start_time": dig_row["start_time"],
                "headstg_file": head_row["filename"],
                "headstg_start_time": head_row["start_time"],
                "time_diff_sec": accurate_diff
            })
            unmatched_headstg = unmatched_headstg.drop(closest_idx)
    return pd.DataFrame(matches)

# Run extraction
for animal in ["RCC00059"]: # ["RCC00040", "RCC00041", "RCC00042", "RCC00043", "RCC00045"]:
    search_loc = f"/media/bs00*r/{animal}"
    headstg_start_time = extract_start_times(headstg_prefix, search_loc)
    digital_start_time = extract_start_times(digital_prefix, search_loc)
    
    matched_df = match_headstg_digital_greedy(headstg_start_time, digital_start_time)
    print(matched_df)
    matched_df.to_csv(f"{save_loc}/{animal}_matched_files.csv", index=False)


