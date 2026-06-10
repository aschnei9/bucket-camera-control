import glob
import pickle
import numpy as np
import pandas as pd
import csv
from scipy import stats
from datetime import datetime, timedelta
import matplotlib.pyplot as plt
from matplotlib import rcParams
rcParams["font.family"] = "Arial"
rcParams["pdf.fonttype"] = 42      # Ensures text is saved as real characters
rcParams["ps.fonttype"] = 42
rcParams["svg.fonttype"] = "none"  # Keep SVG text selectable

import matplotlib.patches as patches
from matplotlib.lines import Line2D
import statistics
import seaborn as sns
import textwrap
from sklearn.metrics import accuracy_score, precision_score
from pathlib import Path
import plotly.express as px
import copy
import os
val = '6'
os.environ['OMP_NUM_THREADS'] = val
os.environ['OPENBLAS_NUM_THREADS'] = val
os.environ['NUM_WORKERS'] = val
os.environ['MKL_NUM_THREADS'] = val
os.environ['NUMEXPR_NUM_THREADS'] = val
from collections import Counter
from cross_gait_utils import *

colors = ['blue', 'green', 'red', 'black', 'magenta', 'orange', 'purple', 'brown', 'olive', 'maroon']
max_width = 20 # adjust this value as needed
rung_sampling_Hz = 1000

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

def get_touch_midpoint(list_of_tuples, cross_start):
    midpoints = [(tu[1] - tu[0])/2 + tu[0] for tu in list_of_tuples]
    weights = [tu[1] - tu[0] for tu in list_of_tuples]
    if len(midpoints) == 1:
        return midpoints[0]
    else:
        weighted_total = 0
        for mid_p, wght in zip(midpoints, weights):
            weighted_total += mid_p * wght
        weighted_midpoint = weighted_total / sum(weights)
        return weighted_midpoint

def all_touch_midpoint(cd):
    all_midpoints = []
    all_rungNums = []
    for i in range(len(cd['unmixed_touch_0x5A'])):
        for side_touch in [cd['unmixed_touch_0x5A'], cd['unmixed_touch_0x5B']]:
            clean_touch = [x for x in side_touch[i] if x[1] - x[0] > 30]
            if clean_touch:
                all_rungNums.append(i)
                all_midpoints.append(round(get_touch_midpoint(clean_touch, cd["cross_start"]), 2))
    return all_midpoints, all_rungNums

# version 2025 march
def all_touch_points(cd):
    touch_points = []
    rungNums = []
    for rung_num in range(len(cd['unmixed_touch_0x5A'])):
        for side_touch in [cd['unmixed_touch_0x5A'], cd['unmixed_touch_0x5B']]:
            cur_rung = side_touch[rung_num]
            for touch in cur_rung:
                cur, end_touch = touch
                cur = cur - cd["cross_start"]
                end_touch = end_touch - cd["cross_start"]
                while cur < end_touch:
                    mid_point = (cur + min(cur + cd["touch_mean"], end_touch)) / 2
                    touch_points.append(mid_point)
                    rungNums.append(rung_num)
                    cur += cd["touch_mean"]
    touch_points = np.array(touch_points)
    rungNums = np.array(rungNums)
    sorted_indices = np.argsort(touch_points)
    return touch_points[sorted_indices], rungNums[sorted_indices]

# version 2026 April
# def all_touch_points(cd):
#     touch_points = []
#     rungNums = []
#     for rung_num in range(len(cd['unmixed_touch_0x5A'])):
#         for side_touch in [cd['unmixed_touch_0x5A'], cd['unmixed_touch_0x5B']]:
#             cur_rung = side_touch[rung_num]
#             for touch in cur_rung:
#                 cur, end_touch = touch
#                 if end_touch - cur > 100:
#                     touch_points.append((cur - cd["cross_start"] + end_touch - cd["cross_start"])/2)
#                     rungNums.append(rung_num)
#     touch_points = np.array(touch_points)
#     rungNums = np.array(rungNums)
#     sorted_indices = np.argsort(touch_points)
#     return touch_points[sorted_indices], rungNums[sorted_indices]
    
def get_mse(cd):
    midpoints, rungNumber = all_touch_points(cd)
    x = np.array(midpoints)
    y = np.array(rungNumber)
    slope, intercept, r_value, p_value, std_err = stats.linregress(x, y)
    y_pred = slope * x + intercept
    residuals = y - y_pred
    sum_squared_error = np.sum(residuals**2)
    mean_squared_error = sum_squared_error/len(midpoints)
    # Normalized Mean Squared Error (NMSE)
    nmse = mean_squared_error/cd["touch_mean"]
    return nmse

def flatten(list_of_lists):
    return [item for sublist in list_of_lists for item in sublist]

def get_error(cd):
    return "error" in cd["direction"]

def find_greatest_interval(numbers):
    max_interval = []  # to store the greatest interval found
    current_interval = []  # to store the current valid interval
    numbers = remove_consecutive(numbers, -1)

    for i in range(len(numbers)):
        if not current_interval:  # start a new interval
            current_interval.append(numbers[i])
        else:
            if abs(current_interval[0] - numbers[i]) <= 0.5:  # check if difference is within 0.5
                current_interval.append(numbers[i])  # add number to current interval
            else:  # end the current interval
                if len(current_interval) > len(max_interval):  # check if it's the largest interval found
                    max_interval = current_interval[:]
                current_interval = [numbers[i]]  # start a new interval
    # Check the last interval at the end of the loop
    if len(current_interval) > len(max_interval):
        max_interval = current_interval
    return max_interval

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

def overlap_merging(list_of_tuples, grace_value = 0):
    sorted_list = sorted(list_of_tuples, key=lambda x: x[0])
    merged_list = []
    for start, end in sorted_list:
        if not merged_list or start > merged_list[-1][1] + grace_value:
            merged_list.append((start, end))
        else:
            merged_list[-1] = (merged_list[-1][0], max(merged_list[-1][1], end))
    return merged_list

def is_intersect(interval1, interval2):
    start1, end1 = interval1
    start2, end2 = interval2
    return start1 <= end2 and end1 >= start2

def get_mean(phase_touches, antiphase_touches, s_idx, e_idx):
    all_touch_tuples = flatten(phase_touches[s_idx:e_idx] + antiphase_touches[s_idx:e_idx])
    total = sum([x[0] + x[1] for x in all_touch_tuples])
    count = len(all_touch_tuples) * 2
    if count == 0:
        return -1
    return total/count

# used in entropy.ipynb and pre-trial-d2_vs_ladder-learning-v2.ipynb
def lowest_window_mean(y, num_windows=50):
    y = np.asarray(y)
    # Compute moving window sum using convolution
    window_sums = np.convolve(y, np.ones(num_windows), mode='valid')
    window_means = window_sums / num_windows
    min_mean = np.min(window_means)
    # min_index = np.argmin(window_means)
    return min_mean

def intervals_overlap_time(intervals1, intervals2):
    overlaps = []
    for start1, end1 in intervals1:
        for start2, end2 in intervals2:
            overlap_start = max(start1, start2)
            overlap_end = min(end1, end2)
            if overlap_end - overlap_start > 0:
                overlaps.append(overlap_end - overlap_start)
    return overlaps

def get_rung_matching_stats(cd, threshold = 10):
    num_rung_matched = 0
    rung_match_time = 0
    for i in range(10):
        this_rung_matched = False
        a_rung_touch = cd["unmixed_touch_0x5A"][i]
        b_rung_touch = cd["unmixed_touch_0x5B"][i]
        overlaps = intervals_overlap_time(a_rung_touch, b_rung_touch)
        for overlap in overlaps:
            rung_match_time += overlap
            if overlap > threshold:
                this_rung_matched = True
        if this_rung_matched:
            num_rung_matched += 1
    rung_match_prop = rung_match_time / (cd["cross_end"] - cd["cross_start"])
    return num_rung_matched, rung_match_time, rung_match_prop

# Old version before May 7th 2026
# def unmix_and_anneal_touch(cd, unmix_thsd=30, anneal_thsd = 50, shortest_touch = 50):
#     if "right_to_left" in cd["direction"]:
#         l_touch = [x[:] for x in cd["touch_interval_0x5B"]][::-1]
#         r_touch = [x[:] for x in cd["touch_interval_0x5A"]][::-1]
#     else:
#         l_touch = [x[:] for x in cd["touch_interval_0x5A"]]
#         r_touch = [x[:] for x in cd["touch_interval_0x5B"]]
#     for rungNum in range(10):
#         # remove excessively short touches
#         l_rung = [x for x in l_touch[rungNum] if x[1]-x[0] > shortest_touch]
#         r_rung = [x for x in r_touch[rungNum] if x[1]-x[0] > shortest_touch]    
#         if len(l_rung) == 1 and len(r_rung) == 1:
#             # touch unmixing
#             if abs(l_rung[0][0]-r_rung[0][0]) <= unmix_thsd: # starts very close
#                 durations = (l_rung[0][1]-l_rung[0][0]+1, r_rung[0][1]-r_rung[0][0]+1) # add 1 to prevent division by 0
#                 if durations[0] / durations[1] > 1.7: # A rung touch much longer
#                     r_touch[rungNum] = [] # throw away short right side touch
#                 elif durations[1] / durations[0] > 1.7: # B rung touch much longer
#                     l_touch[rungNum] = [] # throw away short left side touch
#             # touch annealing
#             if abs(l_rung[0][1]-r_rung[0][0]) <= anneal_thsd: # left side touch ends right when right side touch starts
#                 # take out A touch, and make B touch starts whenever A starts
#                 r_touch[rungNum] = [(l_rung[0][0], r_rung[0][1])]
#                 l_touch[rungNum] = []
#             elif abs(r_rung[0][1]-l_rung[0][0]) <= anneal_thsd: # right side touch ends right when left side touch starts
#                 # take out B touch, and make A touch starts whenever B starts
#                 l_touch[rungNum] = [(r_rung[0][0], l_rung[0][1])]
#                 r_touch[rungNum] = []
#         else:
#             l_touch[rungNum] = l_rung
#             r_touch[rungNum] = r_rung
#     return l_touch, r_touch

def unmix_and_anneal_touch(cd, unmix_thsd=30, anneal_thsd = 50, shortest_touch = 50):
    if "right_to_left" in cd["direction"]:
        l_touch = [x[:] for x in cd["touch_interval_0x5B"]][::-1]
        r_touch = [x[:] for x in cd["touch_interval_0x5A"]][::-1]
    else:
        l_touch = [x[:] for x in cd["touch_interval_0x5A"]]
        r_touch = [x[:] for x in cd["touch_interval_0x5B"]]
    for rungNum in range(10):
        # remove excessively short touches
        l_rung = [x for x in l_touch[rungNum] if x[1]-x[0] > shortest_touch]
        r_rung = [x for x in r_touch[rungNum] if x[1]-x[0] > shortest_touch]    
        if len(l_rung) == 1 and len(r_rung) == 1:
            # touch unmixing 1, starts very close
            if abs(l_rung[0][0]-r_rung[0][0]) <= unmix_thsd: # starts very close
                durations = (l_rung[0][1]-l_rung[0][0]+1, r_rung[0][1]-r_rung[0][0]+1) # add 1 to prevent division by 0
                if durations[0] / durations[1] > 1.5: # A rung touch much longer
                    r_touch[rungNum] = [] # throw away short right side touch
                elif durations[1] / durations[0] > 1.5: # B rung touch much longer
                    l_touch[rungNum] = [] # throw away short left side touch
            # touch unmixing 2, ends very close:
            if abs(l_rung[0][1]-r_rung[0][1]) <= unmix_thsd // 2: # ends VERY VERY close
                touched = (min([l_rung[0][0], r_rung[0][0]]),
                           max([l_rung[0][1], r_rung[0][1]]))
                # side assigned to the one that left last
                if l_rung[0][1] > r_rung[0][1]: # left ends last:
                    r_touch[rungNum] = []
                    l_touch[rungNum] = [touched]
                elif l_rung[0][1] < r_rung[0][1]: # right ends last:
                    r_touch[rungNum] = [touched]
                    l_touch[rungNum] = []
            # touch annealing
            if abs(l_rung[0][1]-r_rung[0][0]) <= anneal_thsd: # left side touch ends right when right side touch starts
                # take out A touch, and make B touch starts whenever A starts
                r_touch[rungNum] = [(l_rung[0][0], r_rung[0][1])]
                l_touch[rungNum] = []
            elif abs(r_rung[0][1]-l_rung[0][0]) <= anneal_thsd: # right side touch ends right when left side touch starts
                # take out B touch, and make A touch starts whenever B starts
                l_touch[rungNum] = [(r_rung[0][0], l_rung[0][1])]
                r_touch[rungNum] = []
        else:
            l_touch[rungNum] = l_rung
            r_touch[rungNum] = r_rung
    return l_touch, r_touch


def build_collapsed_touch_count_array(cd):
    cs = cd["cross_start"]
    duration = cd["cross_end"] - cs
    time_array = [0] * duration  # index 0 corresponds to cross_start
    all_touches = flatten(cd["unmixed_touch_0x5A"] + cd["unmixed_touch_0x5B"])
    for start, end in all_touches:
        # Clamp to valid range within the cross duration
        start_idx = max(0, start - cs)
        end_idx = min(duration, end - cs)
        for t in range(start_idx, end_idx):
            time_array[t] += 1
    return time_array

def get_rungNum_touch_v2(target_interval, rungTouch_intervals, side):
    rungTouched = []
    interval_touched = []
    for i, rungTouch_list in enumerate(rungTouch_intervals):
        if rungTouch_list:
            for interval in rungTouch_list:
                if is_intersect(interval, target_interval):
                    rungTouched.append(f"{i}{side}")
                    interval_touched.append(interval)
                    break
    return rungTouched, interval_touched

def uturn_spliter(cd, verbose = 1):
    touched = overlap_merging(flatten(cd["touch_interval_0x5A"] + cd["touch_interval_0x5B"]))
    num_rungs = len(cd["touch_interval_0x5A"])
    touched = [x for x in touched if x[1]- x[0] > 0.2 * rung_sampling_Hz]
    # no splitting
    if len(touched) == 1:
        if verbose > 1: print("exited first check")
        return [cd]
    else:
        # uturns with interruption in the middle often means mouse goes under the rungs
        if verbose > 0:
            print("u-turn with mouse going under rungs, situations are too complicated")
            print(cd["cross_start"])
        return []

def non_empty_list_count(list_of_list):
    return sum(1 for l in list_of_list if len(l) > 0)

from scipy.ndimage import gaussian_filter1d
def get_rungNum_touch(target_interval, rungTouch_intervals):
    rungTouched = []
    for i, rungTouch_list in enumerate(rungTouch_intervals):
        if rungTouch_list:
            for interval in rungTouch_list:
                if is_intersect(interval, target_interval):
                    rungTouched.append(i)
                    break
    return rungTouched

def get_center_of_mass(cd, start, end, verbose = False):
    A_touched_rungNumb = get_rungNum_touch((start, end), cd["unmixed_touch_0x5A"])
    B_touched_rungNumb = get_rungNum_touch((start, end), cd["unmixed_touch_0x5B"])
    all_touched = A_touched_rungNumb + B_touched_rungNumb
    if len(all_touched) > 0:
        return statistics.mean(all_touched)
    else:
        if verbose:
            msg = f'empty center of mass at {cd["cross_start"]}'
            try:
                print(msg + f' at {cd["start_time"]}')
            except:
                print(msg)
        return -1

def get_n_center_of_mass(cd, num_points = 50):
    c_start = cd["cross_start"]
    c_end = cd["cross_end"]
    points = np.linspace(c_start, c_end-1, num_points)
    points = np.ceil(points).astype(int)
    com_list = [get_center_of_mass(cd, sample, sample + 1) for sample in points[1:-1]]
    com_list = [round(x, 3) for x in com_list if x >= 0]
    return com_list

def get_n_speed(cd, n = 10, number_of_rungs = 10, verbose = False):
    # n = 50, will yield 50 speeds, sample 51 center of mass
    com_list = get_n_center_of_mass(cd, num_points = n + 3)    
    if "right_to_left" in cd["direction"]:
        com_list = [number_of_rungs - x for x in com_list]
    step_duration = (cd["cross_end"] - cd["cross_start"])/n
    raw_speed = [round(x/step_duration * 1000, 3) for x in np.diff(com_list)]
    smoothed_speed = [abs(x) for x in gaussian_filter1d(raw_speed, sigma=1)]
    if verbose:
        print(f"Raw speed: {raw_speed}, Unit: # rungs per second")
        print(f"Smoothed : {smoothed_speed}, Unit: # rungs per second")
    return smoothed_speed

def find_consistent_two_rung_periods(cd, sample_gap=10, ignore_start_end = True):
    """Identify periods where the same two rungs are consistently touched.
    
    Args:
        cd: Dictionary containing touch data
        sample_gap: Time window size (ms) to analyze
        ignore_start_end: whether exclude the 2_rung touches at the start or at the end
        
    Returns:
        List of tuples: (rung_pair, start_time, end_time, duration_ms)
    """
    cur_s = cd["cross_start"]
    cur_e = cd["cross_end"]
    periods = []
    current_pair = None
    current_start = None
    
    while cur_s + sample_gap <= cur_e:
        cur_s += sample_gap
        interval = (cur_s - sample_gap, cur_s)
        # Get touched rungs in current interval
        a_touched, _ = get_rungNum_touch_v2(interval, cd["unmixed_touch_0x5A"], "A")
        b_touched, _ = get_rungNum_touch_v2(interval, cd["unmixed_touch_0x5B"], "B")
        touched = frozenset(a_touched + b_touched)  # frozenset for hashability
        if len(touched) == 2:
            if current_pair is None:
                # New two-rung touch detected
                current_pair = touched
                current_start = interval[0]
            elif touched == current_pair: # Same pair continues
                pass
            else:
                # Different pair detected - finalize current period
                if current_start is not None:
                    duration = interval[0] - current_start
                    periods.append((current_pair, current_start, interval[0], duration))
                # Start tracking new pair
                current_pair = touched
                current_start = interval[0]
        else:
            # Finalize current period if exists
            if current_pair is not None:
                duration = interval[0] - current_start
                # if ignore_start_end, then don't add the first 2 rung touch
                if ignore_start_end and current_start == cd["cross_start"]:
                    continue
                periods.append((current_pair, current_start, interval[0], duration))
            current_pair = None
            current_start = None
            
    # Add final period if ignore_start_end == False
    if (current_pair is not None) and (not ignore_start_end):
        duration = cur_e - current_start
        periods.append((current_pair, current_start, interval[0], duration))

    if len(periods) == 0:
        return 0
    else:
        periods = sorted(periods, key=lambda x: x[-1])
        longest_two_rung_touch = periods[-1][-1]
        return longest_two_rung_touch

def side_offset_helper(base_side, oppo_side, left_to_right):
    if not left_to_right:
        base_side = base_side[::-1]
        oppo_side = oppo_side[::-1]
    oppo_side_offset = []
    # assume both base_side and oppo_side are sorted
    for i, rung in enumerate(base_side):
        if not rung:
            continue
        for touch in rung:
            offset_found = False
            for oppo_rung in oppo_side[i:]:
                if not oppo_rung:
                    continue
                for oppo_touch in oppo_rung:
                    diff = oppo_touch[0] - touch[0]
                    if diff > 0 and not offset_found:
                        oppo_side_offset.append(diff)
                        offset_found = True # only record the closest offset
    return oppo_side_offset

def calculate_side_offset(cross_dict):
    sideA, sideB = cross_dict["unmixed_touch_0x5A"], cross_dict["unmixed_touch_0x5A"]
    left_to_right = True if "left_to_right" in cross_dict["direction"] else False
    baseA_offset = side_offset_helper(sideA, sideB, left_to_right)
    baseB_offset = side_offset_helper(sideB, sideA, left_to_right)
    return baseA_offset, baseB_offset

def gen_graph_less(filled_arr, num_samples, num_rungs, tmin, cd, buffer = 500,
                   fig_size = [4,4], show_right_end = False, ax = None, has_legend = True,
                   labs = ['A side', 'B side'], shade_thsd = False):
    if ax is None:
        fig, ax = plt.subplots(figsize=fig_size)
    ax.set_xlim(0, num_samples)
    ax.set_ylim(-1, 10)
    ax.set_yticks(range(0, 10))  # Include every number from 1 to 10
    ax.set_ylabel("Rung Number", fontsize=15)
    ax.set_xlabel('Time (ms)', fontsize=15)
    for i in range(num_rungs * 2):
        if i%2:
            ax.plot(filled_arr[i] + i//2 - 0.15, color = colors[i//2], linestyle='--', linewidth = 0.9)
        else:
            ax.plot(filled_arr[i] + i//2 + 0.15, color = colors[i//2], alpha = 0.6, linewidth = 0.9)
    handles, labels = ax.get_legend_handles_labels()
    if not handles:  # In case no lines triggered the automatic legend
        handles = [plt.Line2D([0], [0], color='black', alpha=0.6, linewidth=0.5),
                   plt.Line2D([0], [0], color='black', linestyle='--', linewidth=0.7)]
        labels = labs
    if show_right_end:
        ax.axvline(x=filled_arr.shape[1], color='red', linewidth=1)
    if shade_thsd:
        high_count = filled_arr.sum(axis=0)
        binary_mask = high_count >= shade_thsd * 0.2 # "high" in filled_arr is 0.2
        changes = np.diff(binary_mask.astype(int))
        # Find starts and ends of contiguous regions
        starts = np.where(changes == 1)[0] + 1
        ends = np.where(changes == -1)[0] + 1
        # If the region starts or ends high, we don't care => if binary_mask[0]: starts = np.insert(starts, 0, 0) => if binary_mask[-1]: ends = np.append(ends, len(binary_mask))
        for x_start, x_end in zip(starts, ends):
            width = x_end - x_start
            tmp = (filled_arr[:, x_start] > 0) | (filled_arr[:, x_end] > 0)
            rung_touched = np.where(tmp)[0]//2
            y_start = min(rung_touched) - 0.2
            height = max(rung_touched) - y_start + 0.4
            rect = patches.Rectangle((x_start, y_start), width, height,
                             linewidth=0, edgecolor=None,
                             facecolor='gray', alpha=0.3)
            ax.add_patch(rect)
            # ax.axvspan(start, end, color='gray', alpha=0.3)
    if has_legend:
        ax.legend(handles, labels, loc='center left', bbox_to_anchor=(1, 0.5), frameon=False)
    sns.despine()
    ax.tick_params(axis='both', which='major', labelsize=12)

def gen_graph_rect(filled_arr, num_samples, num_rungs, fig_size=[8,4], ax=None, has_legend = True, labs = ["A side", "B side"]):
    if ax is None:
        fig, ax = plt.subplots(figsize=fig_size)
    
    ax.set_xlim(0, num_samples)
    ax.set_ylim(0, num_rungs)
    ax.set_ylabel("Rung Number", fontsize=15)
    ax.set_xlabel("Time (ms)", fontsize=15)

    active_bar_height = 0.3
    lift = 0.5
    red_y_pos = lift + 0.2
    blue_y_pos = lift - 0.2
    ax.set_yticks([x + lift for x in range(0, num_rungs)], range(0, num_rungs))
    
    # Loop over rungs
    for rung in range(num_rungs):
        ax.axhline(y=rung+blue_y_pos, color='blue', alpha = 1, linewidth = 0.5)
        ax.axhline(y=rung+red_y_pos, color='red', alpha = 1, linewidth = 0.5)
        # Even index = A side, odd index = B side
        for side in [0, 1]:
            signal = filled_arr[2*rung + side]
            # Find contiguous "on" regions
            on = signal > 0
            changes = np.diff(on.astype(int))
            starts = np.where(changes == 1)[0] + 1
            ends   = np.where(changes == -1)[0] + 1

            # Handle case when starts or ends are open
            if on[0]:
                starts = np.insert(starts, 0, 0)
            if on[-1]:
                ends = np.append(ends, len(signal))

            # Plot rectangles for each active region
            for s, e in zip(starts, ends):
                rect = patches.Rectangle(
                    (s, rung + (red_y_pos if side==0 else blue_y_pos)),  # (x,y)
                    e - s,                  # width = duration
                    active_bar_height,      # thickness
                    facecolor="red" if side==0 else "blue",
                    alpha=1
                )
                ax.add_patch(rect)
            
    legend_elements = [
        Line2D([0], [0], color='red', lw=6, label=labs[0]),
        Line2D([0], [0], color='blue', lw=6, label=labs[1])
    ]
    if has_legend:
        ax.legend(handles=legend_elements, loc='center left', bbox_to_anchor=(1, 0.5), frameon=False)
    # ax.axvline(x=filled_arr.shape[1], color='red', linewidth=1)
    return ax


def inspect_cross_less(all_crosses, idx, data = "unmixed_touch", ax = None, has_legend = True,
                       shade_thsd = False, fig_size = [4,4], buffer = 500):
    '''
    Visual mouse crosses, "data" variable can only be "unmixed_touch" or "touch_interval"
    '''
    cd = all_crosses[idx]
    if data == "unmixed_touch":
        labs = ["left side", "right side"]
    elif data == "touch_interval":
        labs = ["A side", "B side"]
    else:
        print("data must be one of 'unmixed_touch' or 'touch_interval'")
        return
    filled_arr, num_samples, num_rungs, tmin = gen_rungTouch_image_arr(cd[f'{data}_0x5A'], cd[f'{data}_0x5B'], buffer)
    gen_graph_less(filled_arr, num_samples, num_rungs, tmin, cd, labs = labs, has_legend = has_legend,
                   shade_thsd = shade_thsd, fig_size = fig_size, ax = ax)

def inspect_cross_rect(all_crosses, idx, data = "unmixed_touch", ax = None, has_legend = True,
                       shade_thsd = False, fig_size = [4,4], buffer = 500):
    '''
    Visual mouse crosses, "data" variable can only be "unmixed_touch" or "touch_interval"
    '''
    cd = all_crosses[idx]
    if data == "unmixed_touch":
        labs = ["left side", "right side"]
    elif data == "touch_interval":
        labs = ["A side", "B side"]
    else:
        print("data must be one of 'unmixed_touch' or 'touch_interval'")
        return
    filled_arr, num_samples, num_rungs, tmin = gen_rungTouch_image_arr(cd[f'{data}_0x5A'], cd[f'{data}_0x5B'], buffer)
    gen_graph_rect(filled_arr, num_samples, num_rungs, fig_size = fig_size, ax = ax, has_legend = has_legend)


def direction_helper(touch_interval):
    start_end_rung_tuples = []
    for rungNum, touches in enumerate(touch_interval):
        for touch in touches:
            start_end_rung_tuples.append((touch[0], touch[1], rungNum))
    return start_end_rung_tuples
    
def get_direction(cd, right_rungs = [5,6,7,8,9], left_rungs = [0,1,2,3,4]):
    '''
    Get the direciton of mouse crosses
    For start position, get the rung with the earliest start.
    For end position, get the rung with the lastest end.
    test case:
    'unmixed_touch_0x5A': [[], [(150112, 150466)], [], [(149597, 150207)], [], [], [(148312, 149890)], [], [(148312, 149337)], []]
    'unmixed_touch_0x5B': [[], [(150151, 150265)], [(149916, 150331)], [], [(149407, 150057)], [(148880, 148933), (149854, 149880)], [], [(148312, 149503)], [(148991, 149094)], []]}
    '''
    start_end_rung_tuples = direction_helper(cd["touch_interval_0x5A"]) + direction_helper(cd["touch_interval_0x5B"])
    leave_last = sorted(start_end_rung_tuples, key = lambda x:x[1])[-1]
    touch_first = sorted(start_end_rung_tuples, key = lambda x:x[0])[0]
    start_L = (touch_first[2] in left_rungs)
    end_L = (leave_last[2] in left_rungs)
    start_R = (touch_first[2] in right_rungs)
    end_R = (leave_last[2] in right_rungs)
    if cd["cross_end"] - cd["cross_start"] < 1500: # impossible to do a uturn
        # deal with case where the mouse start from left side of the ladder, jump to the end without touching the other side
        if start_L:
            return "left_to_right"
        elif start_R:
            return "right_to_left"
    if start_L and end_R:
        return "left_to_right"
    elif start_R and end_L:
        return "right_to_left"
    elif start_R and end_R:
        return "right_enter_uturn"
    elif start_L and end_L:
        return "left_enter_uturn"
    else:
        return "jimmy_confused" 

def cross_processing(cd, category_dict, subtype_dict, obj, animal, objs_loc,
                     verbose = False, allow_interval = 2, discard_touch_sensing_error = True):
    cd.pop('frame_sample_dict_camera1', 'Key not found')
    cd.pop('frame_sample_dict_camera2', 'Key not found')

    obj_str_time = obj['start_date_time'].strftime('%Y-%m-%d_%H-%M-%S')
    cd["animal"] = animal
    c_start = cd["cross_start"]
    c_end = cd["cross_end"]
    start_time = obj['start_date_time'] + timedelta(seconds = c_start/1000)
    cd["start_time"] = start_time
    cd["str_start_time"] = start_time.strftime("%Y-%m-%d\n%H-%M-%S.%f")[:-3]
    for cam in ["camera1", "camera2"]: # have to do this before splitting crosses into multiple crosses
        s, e = cd["cross_start"], cd["cross_end"]
        path = f"{objs_loc}/{animal}/cross_clips/{obj_str_time}/{cam}/{animal}_{cam}_startAt{obj_str_time}_sample{s}-{e}.mp4"
        if os.path.isfile(path):
            windows_path = path.replace("/media", "\\\\172.21.115.85").replace("/", "\\")
            cd[cam] = windows_path
        else:
            if verbose:
                print(path)
            cd[cam] = "no video"
    on_ladder = overlap_merging(flatten(cd["touch_interval_0x5A"] + cd["touch_interval_0x5B"]))
    if not on_ladder:
        if verbose: print("no on_ladder time, throwing out")
        return
    elif len(on_ladder) > allow_interval:
        if verbose: print("situation too complicated, give up")
        return
    ls = max(on_ladder, key=lambda x: x[1] - x[0]) # ls: longest stay on the ladder
    if ls[0] != cd["cross_start"] or cd["cross_end"] != ls[1]:
        cd["cross_start"], cd["cross_end"] = ls
        for rung in cd["touch_interval_0x5A"] + cd["touch_interval_0x5B"]:
            for touch in rung:
                if not is_intersect(ls, touch):
                    rung.remove(touch)
    cross_duration = cd["cross_end"] - cd["cross_start"]
    if cd["cross_start"] == 0:
        if verbose: print("cross happened between files, discard")
        return
    cd["onladder_duration"] = cross_duration
    cd["direction"] = get_direction(cd)
    if cd["direction"] == "jimmy_confused":
        if verbose:
            print("direction is Jimmy confused")
        return
    cd["unmixed_touch_0x5A"], cd["unmixed_touch_0x5B"] = unmix_and_anneal_touch(cd)
    cd["is_uturn"] = 1 if "uturn" in cd["direction"] else 0
    durations_A = [x[1] - x[0] for x in flatten(cd["unmixed_touch_0x5A"])]
    durations_B = [x[1] - x[0] for x in flatten(cd["unmixed_touch_0x5B"])]
    all_touches = flatten(cd["unmixed_touch_0x5A"] + cd["unmixed_touch_0x5B"])
    cd["num_of_touches"] = len(all_touches)
    cd["max_touch_time"] = max(durations_A + durations_B)
    if cd["max_touch_time"] > cross_duration * 0.95:
        if durations_A and max(durations_A) > cross_duration * 0.95:
            print("0x5A side:", cd["unmixed_touch_0x5A"], "touch durations: ", durations_A)
        if durations_B and max(durations_B) > cross_duration * 0.95:
            print("0x5B side:", cd["unmixed_touch_0x5B"], "touch durations: ", durations_B)
        strategy = "not skipping"
        if discard_touch_sensing_error:
            strategy = "skipping"
            print(f"At {start_time.strftime('%Y-%m-%d %H-%M-%S')} touch is longs as cross duration {cross_duration}, {strategy}")
            return
        else:
            print(f"At {start_time.strftime('%Y-%m-%d %H-%M-%S')} touch is longs as cross duration {cross_duration}, {strategy}")
    last_touch = max(  all_touches, key=lambda x: x[1] + (0.005 * (x[1] - x[0]))  ) # tie breaker at the end
    cd["last_duration"] = last_touch[1] - last_touch[0]
    cd["last_touch_prop"] = cd["last_duration"] / cross_duration
    cd["touch_mean"] = round(statistics.mean(durations_A + durations_B), 3)
    cd["touch_covariance"] = round(np.std([x/cd["touch_mean"] for x in durations_A + durations_B]), 3)
    min_touch_eachSide = min(non_empty_list_count(cd["touch_interval_0x5A"]), non_empty_list_count(cd["touch_interval_0x5B"]))
    if min_touch_eachSide < 2:
        if verbose:
            print("Less than 2 touch each side")
        return
    try:
        cd["reg_mse"] = get_mse(cd)
    except:
        print("get_mse failed")
        cd["reg_mse"] = 999

    count_arr = build_collapsed_touch_count_array(cd)
    for rungContact in [1,2,3,4]:
        touch_length = sum([x == rungContact for x in count_arr])
        cd[f"{rungContact}_touch_time"] = touch_length
        cd[f"{rungContact}_touch_prop"] = touch_length / len (count_arr) # (count_stop - count_start)
    cd["prop2_over_prop3"] = cd["2_touch_time"]/(cd["3_touch_time"] + 1)

    AHLP_lst, AFLP_lst = get_alternating_limp_phase(cd)
    cd["AHLP_list"], cd["AFLP_list"] = AHLP_lst, AFLP_lst
    cd["min_AHLP"] = -1 if not AHLP_lst else min(AHLP_lst)
    cd["max_AFLP"] = -1 if not AFLP_lst else max(AFLP_lst)
    cd["bound_score"] = is_bound(cd)
    
    cd["num_of_rung_touch"] = rungTouched = sum(1 for touch_list in cd["unmixed_touch_0x5A"] + cd["unmixed_touch_0x5B"] if touch_list)
    cd["num_of_rung_matched"], cd["rung_match_time"], cd["rung_match_prop"]= get_rung_matching_stats(cd)
    cd["consistent_two_touch_ms"] = find_consistent_two_rung_periods(cd, sample_gap=10)
    cd["consistent_two_touch_prop"] = cd["consistent_two_touch_ms"] / cross_duration
    # cd["left_side_offset"], cd["right_side_offset"] = calculate_side_offset(cd)
    cd["rungTouch_obj_start"] = obj_str_time
    speed_rec = get_n_speed(cd, n = 11)
    cd["speed_record"] = speed_rec
    cd["speed_mean"] = round(np.mean(speed_rec), 3)
    cd["speed_std"] = round(np.std(speed_rec), 3)
    cd["speed_below_quarter"] = sum(x < cd["speed_mean"]/4 for x in cd['speed_record'])
    cd["speed_consistency"] = cd['speed_mean'] / (cd['speed_std'] + 0.001)
    cd['touch_density'] = cd['num_of_touches'] / (cross_duration + 0.001)
    cd['rung_touch_ratio'] = cd['num_of_rung_touch'] / (cd['num_of_touches'] + 0.001)
    key = f"{obj_str_time}_{cd['cross_start']}"
    cd["key"] = key
    if key in category_dict:
        cd["big_category"] = category_dict[key]
    else:
        cd["big_category"] = "noLabel"
    if key in subtype_dict:
        cd["sub_category"] = subtype_dict[key]
    else:
        cd["sub_category"] = "noLabel"
    return cd