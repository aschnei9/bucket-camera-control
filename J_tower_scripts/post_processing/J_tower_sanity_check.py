#!/usr/bin/env python
# coding: utf-8

import os
import time
import numpy as np
import pandas as pd
from datetime import datetime
import requests

NCPU = '1'
os.environ['OPENBLAS_NUM_THREADS'] = NCPU
os.environ['NUM_WORKERS'] = NCPU
os.environ['MKL_NUM_THREADS'] = NCPU
os.environ['NUMEXPR_NUM_THREADS'] = NCPU
os.environ['OMP_NUM_THREADS'] = NCPU

SLACK_WEBHOOK_URL = "https://hooks.slack.com/services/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"
base = "/media/bs007r"
animals = ["RCC00087", "RCC00086", "RCC00088", "RCC00099"]

def send_touch_update_to_slack(animal, touch_5A, touch_5B, all_touched, num_files, start_time, end_time, missing_files_warning=False):
    msg_lines = [
        f"*Mouse:* `{animal}`",
        f"*Files processed:* `{num_files}`",
        f"*Time range:* `{start_time}` — `{end_time}`",
        "",
        "*Touch durations (seconds)*",
        "*Side A:*"
    ]

    if missing_files_warning:
        msg_lines.insert(0, ":rotating_light: *WARNING — INCOMPLETE DATA!*")
        msg_lines.insert(1, f"*Only {num_files} file(s) found in 4-hour window.*")
        msg_lines.insert(2, "*PLEASE INVESTIGATE IMMEDIATELY.* :rotating_light:")

    for i, t in enumerate(touch_5A):
        msg_lines.append(f"• Rung {i}: `{t:.2f}`")
    msg_lines.append("*Side B:*")
    for i, t in enumerate(touch_5B):
        msg_lines.append(f"• Rung {i}: `{t:.2f}`")
    msg_lines.append("")
    msg_lines.append(f"*All rungs touched?* `{all_touched}`")

    payload = {"text": "\n".join(msg_lines)}
    response = requests.post(SLACK_WEBHOOK_URL, json=payload)

    if response.status_code == 200:
        print("✅ Slack message sent successfully.")
    else:
        print(f"❌ Failed to send Slack message: {response.status_code} — {response.text}")

def get_recent_files(folder_path, hours_back=4):
    new_files = []
    current_time = time.time()
    print(f"  Checking folder: {folder_path}")
    if not os.path.exists(folder_path):
        print(f"  Folder does not exist!")
        return []
    all_files = os.listdir(folder_path)
    for filename in all_files:
        file_path = os.path.join(folder_path, filename)
        if os.path.isfile(file_path):
            file_mod_time = os.path.getmtime(file_path)
            if current_time - file_mod_time <= hours_back * 3600:
                new_files.append(filename)
    return sorted(new_files)

def inspect_csv_file(file_path):
    try:
        df = pd.read_csv(file_path)
        return df
    except Exception as e:
        print(f"Error reading {file_path}: {e}")
        return None

def report_touch_durations(df, num_files=1, animal="unknown", start_time="unknown", end_time="unknown", missing_files_warning=False):
    def compute_touch_duration_seconds(col):
        durations = [0] * 10
        for value in df[col].astype(int):
            for rung in range(10):
                if value & (1 << rung):
                    durations[rung] += 1
        return [ms / 1000.0 for ms in durations]

    touch_5A = compute_touch_duration_seconds('0x5A_touch')
    touch_5B = compute_touch_duration_seconds('0x5B_touch')
    all_rungs_touched = all(t > 0 for t in touch_5A + touch_5B)

    send_touch_update_to_slack(animal, touch_5A, touch_5B, all_rungs_touched, num_files, start_time, end_time, missing_files_warning)

def count_crosses_from_beam_state(df):
    beam_states = df['beam_state'].astype(int).values
    timestamps = df['timestamp'].values

    last_state = None
    current_sequence = []
    current_times = []

    cross_count = 0
    cross_events = []

    for state, ts in zip(beam_states, timestamps):
        if state not in {1, 2, 4}:
            continue
        if state == last_state:
            continue

        current_sequence.append(state)
        current_times.append(ts)
        last_state = state

        if len(current_sequence) > 3:
            current_sequence.pop(0)
            current_times.pop(0)

        if current_sequence == [1, 2, 4]:
            cross_count += 1
            cross_events.append(("Left → Right", current_times[1]))
            current_sequence = []
            current_times = []
        elif current_sequence == [4, 2, 1]:
            cross_count += 1
            cross_events.append(("Right → Left", current_times[1]))
            current_sequence = []
            current_times = []

    print(f"\nEstimated number of crosses: {cross_count}")
    for direction, ts in cross_events:
        readable = datetime.fromtimestamp(ts).strftime("%b %d, %Y %I:%M:%S %p")
        print(f"  {direction} — {readable}")
    return cross_count


sleep_hours = 4
sleep_seconds = sleep_hours * 3600

while True:
    time.sleep(sleep_seconds)
    for animal in animals:
        digi_folder = f"{base}/{animal}/touch_digital"
        recent_files = get_recent_files(digi_folder, hours_back=4)
        print(f"\nRecent files for {animal}: {recent_files}")
    
        if recent_files:
            print(f"\n=== {animal} ===")
            dfs = []
            for file_name in recent_files[-8:]:  
                file_path = os.path.join(digi_folder, file_name)
                df = inspect_csv_file(file_path)
                if df is not None:
                    dfs.append(df)
    
            if dfs:
                combined_df = pd.concat(dfs, ignore_index=True)
                try:
                    start_ts = combined_df["timestamp"].iloc[0]
                    end_ts = combined_df["timestamp"].iloc[-1]
                    start_time = datetime.fromtimestamp(start_ts).strftime("%b %d, %Y %I:%M %p")
                    end_time = datetime.fromtimestamp(end_ts).strftime("%b %d, %Y %I:%M %p")
                except Exception:
                    start_time = "Unknown"
                    end_time = "Unknown"

                missing_files = len(dfs) < 8

                report_touch_durations(
                    combined_df,
                    num_files=len(dfs),
                    animal=animal,
                    start_time=start_time,
                    end_time=end_time,
                    missing_files_warning=missing_files
                )

                count_crosses_from_beam_state(combined_df)
        else:
            print(f"No recent files found for {animal}.")
