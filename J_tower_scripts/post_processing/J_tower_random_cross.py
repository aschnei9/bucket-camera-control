#!/usr/bin/env python3
import os, time, random, glob, re, pickle, sys, traceback
from datetime import datetime

import numpy as np
import matplotlib
matplotlib.use("Agg")  # headless-safe backend
import matplotlib.pyplot as plt

from slack_sdk import WebClient
from slack_sdk.errors import SlackApiError

NCPU = '1'
os.environ['OPENBLAS_NUM_THREADS'] = NCPU
os.environ['NUM_WORKERS'] = NCPU
os.environ['MKL_NUM_THREADS'] = NCPU
os.environ['NUMEXPR_NUM_THREADS'] = NCPU
os.environ['OMP_NUM_THREADS'] = NCPU

BASE_DIR    = "/media/bs007r"
ANIMALS     = ["RCC00086", "RCC00087", "RCC00088", "RCC00099"]
HOURS_BACK  = 4
TMP_DIR     = "/tmp"
RUN_EVERY_H = 4



def pick_recent_cross_folder(cross_clip_dir: str, hours: int) -> str:
    now = time.time()
    window = hours * 3600
    if not os.path.isdir(cross_clip_dir):
        raise RuntimeError(f"cross_clip_dir not found: {cross_clip_dir}")

    recent = [
        os.path.join(cross_clip_dir, d)
        for d in os.listdir(cross_clip_dir)
        if os.path.isdir(os.path.join(cross_clip_dir, d))
        and (now - os.path.getmtime(os.path.join(cross_clip_dir, d)) <= window)
    ]
    if not recent:
        raise RuntimeError(f"No cross folders found in last {hours} hours.")
    return random.choice(recent)


def pick_random_mp4(cross_folder: str) -> str:
    mp4s = glob.glob(os.path.join(cross_folder, "camera1", "*.mp4")) + \
           glob.glob(os.path.join(cross_folder, "camera2", "*.mp4"))
    if not mp4s:
        raise RuntimeError("No mp4 files inside selected cross folder.")
    return random.choice(mp4s)


def parse_sample_range_from_name(basename: str):
    m = re.search(r"sample(\d+)-(\d+)\.mp4$", basename)
    if not m:
        raise RuntimeError(f"Cannot parse sample range from mp4 name: {basename}")
    return int(m.group(1)), int(m.group(2))


def find_matching_rungtouch_file(rung_dir: str, animal: str, cross_dt: datetime) -> str:
    pat = re.compile(
        rf"rungTouch_{animal}_(\d{{4}}-\d{{2}}-\d{{2}}_\d{{2}}-\d{{2}}-\d{{2}})_To_"
        rf"(\d{{4}}-\d{{2}}-\d{{2}}_\d{{2}}-\d{{2}}-\d{{2}})\.pkl$"
    )

    candidates = glob.glob(os.path.join(rung_dir, f"rungTouch_{animal}_*_To_*.pkl"))
    for fp in candidates:
        m2 = pat.search(os.path.basename(fp))
        if not m2:
            continue
        start_dt = datetime.strptime(m2.group(1), "%Y-%m-%d_%H-%M-%S")
        end_dt   = datetime.strptime(m2.group(2), "%Y-%m-%d_%H-%M-%S")
        if start_dt <= cross_dt <= end_dt:
            return fp

    raise RuntimeError("No matching rungTouch file found.")


def match_valid_cross(obj, clip_s0: int, clip_s1: int):
    valid_crosses = obj["valid_crosses"]
    for c in valid_crosses:
        cs, ce = c["cross_start"], c["cross_end"]
        if not (clip_s1 < cs or clip_s0 > ce):
            return c
    raise RuntimeError("No valid_cross matches this mp4 (sample mismatch).")


def extract_touch_events(cross_match):
    touchA = cross_match["touch_interval_0x5A"]
    touchB = cross_match["touch_interval_0x5B"]
    cs = cross_match["cross_start"]

    events = []
    for rung_idx, ints in enumerate(touchA):
        for (s, e) in ints:
            events.append(((s - cs) / 1000, rung_idx, "A"))
    for rung_idx, ints in enumerate(touchB):
        for (s, e) in ints:
            events.append(((s - cs) / 1000, rung_idx, "B"))

    events.sort(key=lambda x: x[0])
    return events


def save_touch_plot(events, animal, cross_key, basename, out_dir=TMP_DIR):
    if not events:
        return None

    t_rel = [e[0] for e in events]
    r_idx = [e[1] for e in events]

    plt.figure(figsize=(6, 4))
    plt.scatter(t_rel, r_idx)
    plt.xlabel("time within cross (s)")
    plt.ylabel("rung index")
    plt.title("rung touches corresponding to this mp4")
    plt.grid(True, alpha=0.3)

    plot_png = os.path.join(
        out_dir,
        f"{animal}_{cross_key}_{basename.replace('.mp4','')}_touches.png"
    )
    plt.savefig(plot_png, dpi=200, bbox_inches="tight")
    plt.close()
    return plot_png


def slack_client():
    bot_token = os.environ["SLACK_BOT_TOKEN"]
    return WebClient(token=bot_token)


def post_text(client, text):
    channel_id = os.environ["SLACK_CHANNEL_ID"]
    client.chat_postMessage(channel=channel_id, text=text)


def upload_file(client, filepath, title, comment=None):
    channel_id = os.environ["SLACK_CHANNEL_ID"]
    client.files_upload_v2(
        channel=channel_id,
        file=filepath,
        title=title,
        initial_comment=comment
    )


def run_for_one_animal(client, animal: str):
    cross_clip_dir = f"{BASE_DIR}/{animal}/cross_clips"
    rung_dir       = f"{BASE_DIR}/{animal}/rungTouch_objs"

    # Pick random cross folder
    cross_folder = pick_recent_cross_folder(cross_clip_dir, HOURS_BACK)
    cross_key = os.path.basename(cross_folder)
    cross_dt = datetime.strptime(cross_key, "%Y-%m-%d_%H-%M-%S")
    cross_dt_human = cross_dt.strftime("%b %d, %Y %I:%M:%S %p")

    # Pick random mp4
    mp4 = pick_random_mp4(cross_folder)
    basename = os.path.basename(mp4)

    # Parse sample range
    clip_s0, clip_s1 = parse_sample_range_from_name(basename)

    # Find rungTouch pkl
    rung_fp = find_matching_rungtouch_file(rung_dir, animal, cross_dt)

    # Load and match valid_cross
    with open(rung_fp, "rb") as f:
        obj = pickle.load(f)

    cross_match = match_valid_cross(obj, clip_s0, clip_s1)
    duration_sec = cross_match["cross_duration"]
    direction    = cross_match.get("direction", "unknown")

    # Extract events + plot
    events   = extract_touch_events(cross_match)
    plot_png = save_touch_plot(events, animal, cross_key, basename, TMP_DIR)

    # Summary text
    summary = (
        f"*Random cross clip selected*\n"
        f"• Animal: `{animal}`\n"
        f"• Clip: `{basename}`\n"
        f"• Folder time: {cross_dt_human}\n"
        f"• Duration: {duration_sec:.3f} s\n"
        f"• Direction: `{direction}`\n"
        f"• # touches: {len(events)}"
    )

    # Post to Slack
    post_text(client, summary)
    upload_file(client, mp4, basename, "Video clip")
    if plot_png and os.path.exists(plot_png):
        upload_file(client, plot_png, os.path.basename(plot_png), "Rung-touch plot")

    print(f"✅ Posted for {animal}")


def one_cycle():
    """Runs once over all animals."""
    client = slack_client()
    cycle_start = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    print(f"\n=== Cycle start {cycle_start} ===")

    for animal in ANIMALS:
        try:
            run_for_one_animal(client, animal)
        except Exception as e:
            err = f"⚠️ Animal {animal} failed: {e}"
            print(err)
            print(traceback.format_exc())
            try:
                post_text(client, err)
            except Exception:
                pass

    print("=== Cycle complete ===\n")


def main_loop():
    interval_sec = RUN_EVERY_H * 3600

    while True:
        t0 = time.time()
        one_cycle()

        elapsed = time.time() - t0
        sleep_for = max(0, interval_sec - elapsed)

        next_run = datetime.fromtimestamp(time.time() + sleep_for).strftime("%Y-%m-%d %H:%M:%S")
        print(f"Sleeping {sleep_for/3600:.2f} hours. Next run at {next_run}.\n")

        time.sleep(sleep_for)


if __name__ == "__main__":
    try:
        main_loop()
    except KeyboardInterrupt:
        print("\nStopped by user (Ctrl+C).")
        sys.exit(0)
