#!/usr/bin/env python
# coding: utf-8

# # Random recent cross clip
# 
# 1. **Touch intervals are plotted as horizontal bars**
#    - left edge = touch start
#    - right edge = touch end
# 

# In[ ]:


import os, time, random, glob, re, pickle, sys
from datetime import datetime

import numpy as np
import matplotlib.pyplot as plt

try:
    from slack_sdk import WebClient
    from slack_sdk.errors import SlackApiError
    SLACK_AVAILABLE = True
except Exception:
    SLACK_AVAILABLE = False
    print("Slack SDK not installed. Slack posting disabled.")


# ## 1. Configuration

# In[ ]:


NCPU = '1'
os.environ['OPENBLAS_NUM_THREADS'] = NCPU
os.environ['NUM_WORKERS'] = NCPU
os.environ['MKL_NUM_THREADS'] = NCPU
os.environ['NUMEXPR_NUM_THREADS'] = NCPU
os.environ['OMP_NUM_THREADS'] = NCPU

BASE_DIR    = "/media/bs007r"
ANIMALS     = ["RCC00099", "RCC00107", "RCC00109", "RCC00106"]
HOURS_BACK  = 4
TMP_DIR     = "/tmp"
RUN_EVERY_H = 4
N_RUNGS     = 10   # rung indices 0-9 on each side


# ## 2. File-selection helpers

# In[ ]:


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
    mp4s = glob.glob(os.path.join(cross_folder, "camera1", "*.mp4")) +            glob.glob(os.path.join(cross_folder, "camera2", "*.mp4"))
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


# ## 3. Touch extraction

# In[ ]:


def extract_touch_intervals(cross_match):
    touchA = cross_match["touch_interval_0x5A"]
    touchB = cross_match["touch_interval_0x5B"]
    cs = cross_match["cross_start"]

    events = []
    for rung_idx, ints in enumerate(touchA):
        for (s, e) in ints:
            events.append({
                "start": (s - cs) / 1000,
                "end":   (e - cs) / 1000,
                "rung":  rung_idx,
                "side":  "A"
            })

    for rung_idx, ints in enumerate(touchB):
        for (s, e) in ints:
            events.append({
                "start": (s - cs) / 1000,
                "end":   (e - cs) / 1000,
                "rung":  rung_idx,
                "side":  "B"
            })

    events.sort(key=lambda x: x["start"])
    return events


# ## 4. Plotting touch durations as bars

# In[ ]:


def save_touch_interval_plot(events, animal, cross_key, basename, out_dir=TMP_DIR, show=True):
    if not events:
        return None

    fig, ax = plt.subplots(figsize=(9, 4.8))

    side_offset = {"A": -0.12, "B": 0.12}
    side_color  = {"A": "tab:blue", "B": "tab:orange"}

    for ev in events:
        start = ev["start"]
        end = ev["end"]
        width = max(0, end - start)
        y = ev["rung"] + side_offset[ev["side"]]

        ax.barh(
            y=y,
            width=width,
            left=start,
            height=0.22,
            align="center",
            color=side_color[ev["side"]],
            edgecolor="black",
            linewidth=0.5,
            alpha=0.85
        )

    handles = []
    labels = []
    for side in ["A", "B"]:
        h = plt.Line2D([0], [0], color=side_color[side], lw=6)
        handles.append(h)
        labels.append(f"Side {side}")

    ax.legend(handles, labels, loc="upper right")
    ax.set_xlabel("time within cross (s)")
    ax.set_ylabel("rung index")
    ax.set_title("rung touch intervals corresponding to this mp4")
    ax.grid(True, axis="x", alpha=0.3)
    ax.set_axisbelow(True)

    ax.set_yticks(range(N_RUNGS))
    ax.set_ylim(-0.6, N_RUNGS - 1 + 0.6)
    ax.invert_yaxis()

    max_end = max(ev["end"] for ev in events)
    ax.set_xlim(0, max_end + 0.05)

    plot_png = os.path.join(
        out_dir,
        f"{animal}_{cross_key}_{basename.replace('.mp4','')}_touch_intervals.png"
    )

    plt.tight_layout()
    plt.savefig(plot_png, dpi=200, bbox_inches="tight")
    if show:
        plt.show()
    else:
        plt.close(fig)

    return plot_png


# ## 5. Slack helpers

# In[ ]:


def slack_client():
    if not SLACK_AVAILABLE:
        raise RuntimeError("Slack SDK not installed.")
    bot_token = os.environ["SLACK_BOT_TOKEN"]
    return WebClient(token=bot_token)


def upload_file(client, filepath, title, comment=None):
    channel_id = os.environ["SLACK_CHANNEL_ID"]
    return client.files_upload_v2(
        channel=channel_id,
        file=filepath,
        title=title,
        initial_comment=comment
    )


def build_summary_text(animal, basename, cross_dt_human, duration_sec, direction, n_touches):
    return (
        f"🎥 *Random Cross Clip*\n"
        f"*Animal:* `{animal}`\n"
        f"*Time:* {cross_dt_human}\n"
        f"*Clip:* `{basename}`\n"
        f"*Duration:* {duration_sec:.2f} s\n"
        f"*Direction:* `{direction}`\n"
        f"*Touches:* `{n_touches}`"
    )


def build_summary_blocks(animal, basename, cross_dt_human, duration_sec, direction, n_touches):
    return [
        {
            "type": "header",
            "text": {"type": "plain_text", "text": f"🎥 Random Cross Clip — {animal}"}
        },
        {
            "type": "section",
            "fields": [
                {"type": "mrkdwn", "text": f"*Time*\n{cross_dt_human}"},
                {"type": "mrkdwn", "text": f"*Touches*\n`{n_touches}`"},
                {"type": "mrkdwn", "text": f"*Duration*\n`{duration_sec:.2f} s`"},
                {"type": "mrkdwn", "text": f"*Direction*\n`{direction}`"},
            ]
        },
        {
            "type": "section",
            "text": {"type": "mrkdwn", "text": f"*Clip file:* `{basename}`"}
        },
        {"type": "divider"},
    ]


def post_summary_message(client, animal, basename, cross_dt_human, duration_sec, direction, n_touches):
    channel_id = os.environ["SLACK_CHANNEL_ID"]
    summary_text = build_summary_text(animal, basename, cross_dt_human, duration_sec, direction, n_touches)
    blocks = build_summary_blocks(animal, basename, cross_dt_human, duration_sec, direction, n_touches)
    return client.chat_postMessage(channel=channel_id, text=summary_text, blocks=blocks)


# ## 6. Main per-animal workflow

# In[ ]:


def run_for_one_animal(client, animal: str, show_plot=True):
    cross_clip_dir = f"{BASE_DIR}/{animal}/cross_clips"
    rung_dir       = f"{BASE_DIR}/{animal}/rungTouch_objs"

    cross_folder = pick_recent_cross_folder(cross_clip_dir, HOURS_BACK)
    cross_key = os.path.basename(cross_folder)
    cross_dt = datetime.strptime(cross_key, "%Y-%m-%d_%H-%M-%S")
    cross_dt_human = cross_dt.strftime("%b %d, %Y %I:%M:%S %p")

    mp4 = pick_random_mp4(cross_folder)
    basename = os.path.basename(mp4)
    clip_s0, clip_s1 = parse_sample_range_from_name(basename)

    rung_fp = find_matching_rungtouch_file(rung_dir, animal, cross_dt)

    with open(rung_fp, "rb") as f:
        obj = pickle.load(f)

    cross_match = match_valid_cross(obj, clip_s0, clip_s1)
    duration_sec = cross_match["cross_duration"]
    direction = cross_match.get("direction", "unknown")

    events = extract_touch_intervals(cross_match)
    plot_png = save_touch_interval_plot(events, animal, cross_key, basename, TMP_DIR, show=show_plot)

    # Structured Slack summary
    post_summary_message(
        client=client,
        animal=animal,
        basename=basename,
        cross_dt_human=cross_dt_human,
        duration_sec=duration_sec,
        direction=direction,
        n_touches=len(events),
    )

    # Upload the actual files
    upload_file(
        client,
        mp4,
        basename,
        comment=f"Video clip for `{animal}`"
    )
    if plot_png and os.path.exists(plot_png):
        upload_file(
            client,
            plot_png,
            os.path.basename(plot_png),
            comment=f"Rung-touch interval plot for `{animal}`"
        )

    print(f"✅ Posted for {animal}")
    print("Video:", basename)
    print("Touch file:", os.path.basename(rung_fp))
    print("Touches:", len(events))

    return {
        "animal": animal,
        "cross_folder": cross_folder,
        "mp4": mp4,
        "rungtouch_file": rung_fp,
        "cross_duration_sec": duration_sec,
        "direction": direction,
        "events": events,
        "plot_png": plot_png,
    }


# ## 7. Cycle runner

# In[ ]:


def one_cycle():
    client = slack_client()
    cycle_start = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    print(f"\n=== Cycle start {cycle_start} ===")

    for animal in ANIMALS:
        try:
            run_for_one_animal(client, animal, show_plot=False)
        except Exception as e:
            err = f"⚠️ Animal {animal} failed: {e}"
            print(err)
            try:
                channel_id = os.environ["SLACK_CHANNEL_ID"]
                client.chat_postMessage(channel=channel_id, text=err)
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


# ## 8. Run manually

# In[ ]:


# Run once:
one_cycle()

# Run forever:
try:
    main_loop()
except KeyboardInterrupt:
    print("\nStopped by user (Ctrl+C).")
    sys.exit(0)


# In[ ]:




