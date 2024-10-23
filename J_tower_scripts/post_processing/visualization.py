# conda activate /hlabhome/chopra.r/.conda/envs/chopravi/
# export OMP_NUM_THREADS=4
# echo $OMP_NUM_THREADS
# export OPENBLAS_NUM_THREADS=4
# export NUM_WORKERS=1
# export MKL_NUM_THREADS=4
# export NUMEXPR_NUM_THREADS=4

import numpy as np
import gc
import os
import imageio
import shutil
import matplotlib.pyplot as plt
import pickle
from datetime import datetime, timedelta
import seaborn as sns
import matplotlib.pyplot as plt
import textwrap
from moviepy.editor import VideoFileClip, clips_array, ImageClip
import argparse
import os
import sys

rung_sampling_Hz = 1000
colors = ['blue', 'green', 'red', 'cyan', 'magenta', 'yellow', 'black', 'purple', 'orange', 'brown']
max_width = 20 # adjust this value as needed
gen_vid_fps = 20
spacing = rung_sampling_Hz // gen_vid_fps

parser = argparse.ArgumentParser(description='Path to the rungTouch obj file to generate combined cross video.')
parser.add_argument('--rungTouch_obj_file', type=str, required=True, help='Path to the rungTouch file')
args = parser.parse_args()

# example: /media/HlabShare/jimmy_work/als_ladder_data/RCC00023/rungTouch_objs/rungTouch_RCC00023_2024-10-11_20-32-38_To_2024-10-11_21-02-38.pkl
rungTouch_obj_file = args.rungTouch_obj_file

if not os.path.exists(rungTouch_obj_file):
    print(f"Error: File '{rungTouch_obj_file}' does not exist.")
    sys.exit(1)

fname_short = rungTouch_obj_file.split("/")[-1]
f_short = fname_short.split("_")
animal = f_short[1]
obj_start_str = f"{f_short[2]}_{f_short[3]}"
with open(rungTouch_obj_file, 'rb') as f:
    rungTouch_obj = pickle.load(f)

root_path = rungTouch_obj_file.split(animal)[0] + animal
out_base = f"{root_path}/comb_videos/{obj_start_str}"
os.makedirs(out_base, exist_ok = True)
msg = f"Generating combined cross video for: {fname_short}, starts at {obj_start_str}"
num_c = len(rungTouch_obj['valid_crosses'])

def ranges_to_filled_arr(touches, s, e):
    filled_arr = np.zeros((len(touches), e - s), dtype=float)
    for sublist, range_list in zip(filled_arr, touches):
        for start, end in range_list:
            sublist[max(start-s, 0):min(end+1-s, e-s)] = [1] * (min(end+1-s, e-s) - max(start-s, 0))
    return filled_arr

def touch_info_helper(TI, side): # TI for touch interval
    clean_TI = []
    for i, rung_touch in enumerate(TI):
        no_glitch_touch = [t for t in rung_touch if t[1] - t[0] > 0.1 * rung_sampling_Hz]
        if len(no_glitch_touch) == 1:
            start, end = no_glitch_touch[0]
            clean_TI.append((start, end, end - start, f"{i}{side}"))
    return clean_TI

def get_sterotypic_stride(TouchInterval_A, TouchInterval_B):
    all_stride = touch_info_helper(TouchInterval_A, "A") + touch_info_helper(TouchInterval_B, "B")
    all_stride_sorted = sorted(all_stride, key=lambda x: x[2])
    # Step 3: Find the largest set of intervals where each interval length is at most 1.2 times the smallest in the set
    largest_set = []
    for i, stride_i in enumerate(all_stride_sorted):
        current_set = [stride_i]
        for j in range(i+1, len(all_stride_sorted)):
            max_length = max([x[2] for x in current_set])
            min_length = min([x[2] for x in current_set])
            stride_j = all_stride_sorted[j]
            if min_length / 1.3 <= stride_j[2] <= max_length * 1.3:  # Check if the length difference is within 1.2x
                current_set.append(stride_j)
            else:
                break
        # Update the largest set if this set is bigger
        if len(current_set) > len(largest_set):
            largest_set = current_set   
    return largest_set

def gen_rungTouch_image_arr(touch_A, touch_B, buffer):
    num_rungs = len(touch_A)
    interweave_touch = [touch_A[i] if j == 0 else touch_B[i] for i in range(num_rungs) for j in range(2)]
    tmax = np.max([item for sublist in interweave_touch for item in sublist]) + buffer
    tmin = np.min([item for sublist in interweave_touch for item in sublist]) - buffer
    num_samples = tmax - tmin
    filled_arr = np.zeros([num_rungs * 2, num_samples])
    for i in range(filled_arr.shape[0]):
        for touch_interval in interweave_touch[i]:
            filled_arr[i, touch_interval[0]-tmin : touch_interval[1]-tmin] = 0.2
    return filled_arr, num_samples, num_rungs, tmin

# buffer: pick the amount of time to plot before and after the cross starts and ends, respectively
def gen_graph(filled_arr, num_samples, num_rungs, tmin,
              cd, buffer = 500, stero_strides = None):
    fig, ax = plt.subplots(ncols=1, nrows=1, figsize = [8,4.5])
    ax.set_xlim(0, max(num_samples, 6000))
    ax.set_ylim(-1, 10)
    ax.set_yticks(range(0, 10))  # Include every number from 1 to 10
    ax.set_ylabel("Rung Number")
    ax.set_xlabel('Time (ms)')
    # colors = sns.color_palette("tab10")
    for i in range(num_rungs * 2):
        if i%2:
            ax.plot(filled_arr[i] + i//2 - 0.15, color = colors[i//2], linestyle='--', linewidth = 0.9)
        else:
            ax.plot(filled_arr[i] + i//2 + 0.15, color = colors[i//2], alpha = 0.6, linewidth = 0.9)
    if stero_strides:
        if len(stero_strides) > 3:
            for stride in stero_strides:
                stride_start, stride_end, stride_length, loc = stride
                rungNum = int(loc[0])
                up_down = 0.16 if loc[1] == "A" else -0.14
                # Add a marker (e.g., '#' symbol) above the highlight interval
                midpoint = ((stride_start - tmin) + (stride_end - tmin)) // 2
                ax.text(midpoint, rungNum + up_down, '*', color=colors[rungNum], fontsize=6, ha='center', va='center')
    # Custom legend for the dashed and solid lines
    handles, labels = ax.get_legend_handles_labels()
    if not handles:  # In case no lines triggered the automatic legend
        handles = [plt.Line2D([0], [0], color='black', alpha=0.6, linewidth=0.5),
                   plt.Line2D([0], [0], color='black', linestyle='--', linewidth=0.7)]
        labels = ['A side', 'B side']
    ax.legend(handles, labels, loc='center left', bbox_to_anchor=(1, 0.5), frameon=False)
    start_time = rungTouch_obj['start_date_time'] + timedelta(seconds = (tmin+buffer)/1000)
    str_time = start_time.strftime("%Y-%m-%d\n%H:%M:%S.%f")[:-3]
    msg = f'{cd["direction"]}\nWalltime: {str_time}' # 
    wrapped_msg = "\n".join(textwrap.fill(line, width=max_width) for line in msg.splitlines())
    plt.text(1, 0.2, wrapped_msg, ha='center', va='center', 
         transform=ax.transAxes, fontsize=10, bbox=dict(facecolor='white', alpha=0.5))
    sns.despine()
    plt.tight_layout()

def get_frame_number(filename):
    return int(filename.split('/')[-1].replace(".png", ""))

def gen_rung_graph_and_video(cd, video_buffer = 2000):
    png_list = []
    png_dir=f"{out_base}/{animal}_startAt{obj_start_str}_sample{cd['cross_start']}-{cd['cross_end']}"
    os.makedirs(png_dir, exist_ok = True)
    touch_A = cd['touch_interval_0x5A']
    touch_B = cd['touch_interval_0x5B']

    # this is for graph only, have a small buffer (0.5s)
    filled_arr, num_samples, num_rungs, tmin = gen_rungTouch_image_arr(touch_A, touch_B, 500)
    gen_graph(filled_arr, num_samples, num_rungs, tmin, cd, stero_strides = get_sterotypic_stride(touch_A, touch_B))
    graph_path = f"{png_dir}_touchGraph.png"
    plt.savefig(graph_path)

    filled_arr, num_samples, num_rungs, tmin = gen_rungTouch_image_arr(touch_A, touch_B, video_buffer)
    # stero_strides = get_sterotypic_stride(touch_A, touch_B)
    for i in range(0, num_samples, spacing):
        tmp_arr = filled_arr.copy()
        tmp_arr[:, i:] = 0
        gen_graph(tmp_arr, num_samples, num_rungs, tmin, cd)
        # if i < video_buffer + cd["cross_duration"] * 1000:
        #     gen_graph(tmp_arr, num_samples, num_rungs, tmin, cd)
        # else:
        #     gen_graph(filled_arr, num_samples, num_rungs, tmin, cd, stero_strides = stero_strides)
        plt.savefig(f'{png_dir}/{i}')
        png_list.append(f'{png_dir}/{i}.png')
    images = [imageio.imread(png) for png in png_list]
    video_path = f'{png_dir}_crossVideo.mp4'
    imageio.mimsave(video_path, images, fps=gen_vid_fps)
    print(f'Video saved at: {video_path}')
    shutil.rmtree(png_dir)
    return graph_path, video_path

def get_camera_path(camera, cd):
    folder = f"{root_path}/cross_clips/{obj_start_str}/{camera}"
    fname = f"{animal}_{camera}_startAt{obj_start_str}_sample{cd['cross_start']}-{cd['cross_end']}.mp4"
    return f"{folder}/{fname}"

if num_c > 0:
    msg += f" has {num_c} crosses, generating summary videos"
    os.makedirs(out_base, exist_ok = True)
else:
    msg += f" has no crosses, skip"
print(msg)
for cd in rungTouch_obj['valid_crosses']:
    rung_graph_path, rung_video_path = gen_rung_graph_and_video(cd)
    comb_video_path = rung_video_path.replace("crossVideo", "combVideo")
    camera1_video_path = get_camera_path("camera1", cd)
    camera2_video_path = get_camera_path("camera2", cd)
    if not os.path.exists(camera1_video_path):
        print(f"I don't have videos for camera1, skipping {obj_start_str}")
        break
    elif not os.path.exists(camera2_video_path):
        print(f"I don't have videos for camera2, skipping {obj_start_str}")
        break
    else:
        clip1 = VideoFileClip(camera1_video_path)
        clip2 = VideoFileClip(camera2_video_path)
        clip3 = VideoFileClip(rung_video_path).resize((1280,720))
        max_duration = max(clip1.duration, clip2.duration, clip3.duration)
        imgClip = ImageClip(rung_graph_path).set_duration(max_duration).resize((1280,720))
        final_clip = clips_array([[clip1, clip2], [clip3, imgClip]])
        final_clip.write_videofile(comb_video_path, codec="libx264")
        # Release memory!!!
        clip1.close()
        clip2.close()
        clip3.close()
        imgClip.close()
        final_clip.close()
        gc.collect()
