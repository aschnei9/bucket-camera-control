import glob
import pickle
import numpy as np
import pandas as pd
import csv
from scipy import stats
from datetime import datetime, timedelta
import matplotlib.pyplot as plt
import statistics
import seaborn as sns
import textwrap
from sklearn.metrics import accuracy_score, precision_score
from pathlib import Path
import plotly.express as px
import copy

colors = ['blue', 'green', 'red', 'cyan', 'magenta', 'yellow', 'black', 'purple', 'orange', 'brown']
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
    num_rungs = len(cd['touch_interval_0x5A'])
    for i in range(num_rungs):
        for side_touch in [cd['touch_interval_0x5A'], cd['touch_interval_0x5B']]:
            clean_touch = remove_glitch(side_touch)
            if len(clean_touch[i]) > 0:
                all_rungNums.append(i)
                all_midpoints.append(round(get_touch_midpoint(clean_touch[i], cd["cross_start"]), 2))
    return all_midpoints, all_rungNums


# buffer: pick the amount of time to plot before and after the cross starts and ends, respectively
def gen_graph(filled_arr, num_samples, num_rungs, tmin,
              cd, buffer = 500, stero_strides = None):
    fig, ax = plt.subplots(ncols=1, nrows=1, figsize = [8,4.5])
    ax.set_xlim(0, max(num_samples, 6000))
    ax.set_ylim(-1, 10)
    ax.set_yticks(range(0, 10))  # Include every number from 1 to 10
    ax.set_ylabel("Rung Number")
    ax.set_xlabel('Time (ms)')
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
    midpoints, rungNumber = all_touch_midpoint(cd)
    x = np.array(midpoints)
    y = np.array(rungNumber)
    best_fit = (99999, None) # (AIC, model)
    for a in np.arange(0,4):
        deg = a+1
        K = deg + 1
        N = len(x)
        my_fitting = np.polyfit(x, y, deg, full=True)
        if len(my_fitting[1]) != 0: 
            SSE = my_fitting[1][0]
            AIC = N * np.log(SSE/N) + 2*K
            if AIC < best_fit[0]:
                print(f'order {deg} = {AIC}, SSE: {SSE}')
                best_fit = (AIC, my_fitting)
    graph_x = np.linspace(tmin, max(num_samples, 6000) + tmin, 100)
    coefficients = best_fit[1][0]
    ax.plot(graph_x - tmin, np.polyval(coefficients, graph_x), color='red', linewidth=2) # label=f'coefficients: {coefficients}'
    handles, labels = ax.get_legend_handles_labels()
    if not handles:  # In case no lines triggered the automatic legend
        handles = [plt.Line2D([0], [0], color='black', alpha=0.6, linewidth=0.5),
                   plt.Line2D([0], [0], color='black', linestyle='--', linewidth=0.7)]
        labels = ['A side', 'B side']
    ax.legend(handles, labels, loc='center left', bbox_to_anchor=(1, 0.5), frameon=False)
    if "str_start_time" in cd.keys():
        msg = f'{cd["direction"]}\nWalltime: {cd["str_start_time"]}\nMean Square Error: {round(best_fit[1][1][0],3)}'
    else:
        msg = f'{cd["direction"]}\nMean Square Error: {round(best_fit[1][1][0],3)}'
    wrapped_msg = "\n".join(textwrap.fill(line, width=max_width) for line in msg.splitlines())
    plt.text(1, 0.2, wrapped_msg, ha='center', va='center', 
         transform=ax.transAxes, fontsize=10, bbox=dict(facecolor='white', alpha=0.5))
    sns.despine()
    plt.tight_layout()

def all_touch_points(cd):
    touch_points = []
    rungNums = []
    num_rungs = len(cd['touch_interval_0x5A'])
    mean_touch_interval = get_mean_touch_interval(cd)
    for rung_num in range(num_rungs):
        for side_touch in [cd['touch_interval_0x5A'], cd['touch_interval_0x5B']]:
            cur_rung = side_touch[rung_num]
            if len(cur_rung) > 0:
                for touch in side_touch[rung_num]:
                    cur, end_touch = touch
                    cur = cur - cd["cross_start"]
                    end_touch = end_touch - cd["cross_start"]
                    while cur < end_touch:
                        mid_point = (cur + min(cur + mean_touch_interval, end_touch)) / 2
                        touch_points.append(mid_point)
                        rungNums.append(rung_num)
                        cur += mean_touch_interval
    touch_points = np.array(touch_points)
    rungNums = np.array(rungNums)
    sorted_indices = np.argsort(touch_points)
    return touch_points[sorted_indices], rungNums[sorted_indices]

''' based on this cross:
{'middle_beam_broken': [(1356591, 1356713)], 'left_beam_broken_before': (1350703, 1351202), 'right_beam_broken_before': (1356056, 1356573), 'left_beam_broken_after': (1356733, 1356865), 'right_beam_broken_after': (1358132, 1360836), 'direction': 'right_to_left', 'cross_start': 1356562, 'cross_end': 1356763, 'cross_duration': 0.201, 'touch_interval_0x5A': [[], [], [(1356679, 1356716)], [(1356713, 1356759)], [], [], [], [(1356562, 1356592)], [(1356609, 1356643)], []], 'touch_interval_0x5B': [[], [], [], [(1356711, 1356763)], [], [], [(1356631, 1356683)], [], [], []], 'onladder_duration': 154, 'start_time': datetime.datetime(2024, 11, 15, 10, 45, 26, 562000), 'str_start_time': '2024-11-15\n10:45:26.562'
'''
def count_glitch(rungTouch, glitch_threshold = 0.02):
    num_glitch = 0
    for rung in rungTouch:
        glitch_touch = [t for t in rung if t[1] - t[0] < glitch_threshold * rung_sampling_Hz]
        num_glitch += len(glitch_touch)
    return num_glitch

def remove_glitch(rungTouch, glitch_threshold = 0.02):
    clean_rungTouch = []
    for rung in rungTouch:
        no_glitch_touch = [t for t in rung if t[1] - t[0] > glitch_threshold * rung_sampling_Hz]
        clean_rungTouch.append(no_glitch_touch)
    return clean_rungTouch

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
    nmse = mean_squared_error/get_mean_touch_interval(cd)
    return nmse

def flatten(list_of_lists):
    return [item for sublist in list_of_lists for item in sublist]

def calculate_step_durations(cross_dict):
    durations_A = [x[1] - x[0] for x in flatten(remove_glitch(cross_dict["touch_interval_0x5A"]))]
    durations_B = [x[1] - x[0] for x in flatten(remove_glitch(cross_dict["touch_interval_0x5B"]))]
    return durations_A, durations_B

def get_mean_touch_interval(cd, round_up = 3):
    durations_A, durations_B = calculate_step_durations(cd)
    durations = durations_A + durations_B
    if len(durations) < 3:
        print(cd)
    return round(statistics.mean(durations), round_up)

def get_std_touch_interval(cd, round_up = 3):
    durations_A, durations_B = calculate_step_durations(cd)
    durations = durations_A + durations_B
    if len(durations) < 3:
        print(cd)
    if "touch_mean" not in cd.keys():
        cd["touch_mean"] = get_mean_touch_interval(cd)
    mean_duration = cd["touch_mean"]
    if not mean_duration > 0:
        print(f"error, mean duration is {mean_duration}")
    norm_durations = [x/mean_duration for x in durations]
    return round(np.std(norm_durations), round_up)

def get_uturn(cd, uturn_color = "red", non_uturn = "blue"):
    if "uturn" in cd["direction"]:
        return 1
    else:
        return 0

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

def get_num_of_rung_touch(cd):
    rungTouched = 0
    touches = cd["touch_interval_0x5A"] + cd["touch_interval_0x5B"]
    for i, rungTouch_list in enumerate(touches):
        if rungTouch_list:
            rungTouched += 1
    return rungTouched

def get_num_of_touches(cd):
    touches = flatten(cd["touch_interval_0x5A"] + cd["touch_interval_0x5B"])
    return len(touches)

# def intervals_overlap_more_than(intervals1, intervals2, threshold):
#     for start1, end1 in intervals1:
#         for start2, end2 in intervals2:
#             overlap_start = max(start1, start2)
#             overlap_end = min(end1, end2)
#             overlap = overlap_end - overlap_start
#             if overlap > threshold:
#                 return True
#     return False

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
        a_rung_touch = cd["touch_interval_0x5A"][i]
        b_rung_touch = cd["touch_interval_0x5B"][i]
        overlaps = intervals_overlap_time(a_rung_touch, b_rung_touch)
        for overlap in overlaps:
            rung_match_time += overlap
            if overlap > threshold:
                this_rung_matched = True
        if this_rung_matched:
            num_rung_matched += 1
    rung_match_prop = rung_match_time / (cd["cross_end"] - cd["cross_start"])
    return num_rung_matched, rung_match_time, rung_match_prop

def get_3rung_touch_stats(cd, thinning_factor = 10):
    start, end = cd["cross_start"], cd["cross_end"]
    touch_3rung = 0
    for i in range(start, end, thinning_factor):
        num_rung_touch = 0
        for touch_interval in flatten(cd['touch_interval_0x5A'] + cd['touch_interval_0x5B']):
            if touch_interval[0] <= i and touch_interval[1] >= i:
                num_rung_touch += 1
        if num_rung_touch >= 3:
            touch_3rung += 1
    touch_3rung_time = touch_3rung * thinning_factor
    touch_3rung_prop = touch_3rung_time / (end - start)
    return touch_3rung_time, touch_3rung_prop

def get_nRungTouch_stats(cd, thinning_factor = 10):
    start, end = cd["cross_start"], cd["cross_end"]
    touchNRung = np.array([0, 0, 0, 0, 0, 0]) # 0 rung touch, 1 rung touch, ..., 4+ rung touch count
    for i in range(start, end, thinning_factor):
        num_rung_touch = 0
        for touch_interval in flatten(cd['touch_interval_0x5A'] + cd['touch_interval_0x5B']):
            if touch_interval[0] <= i and touch_interval[1] >= i:
                num_rung_touch += 1
        if num_rung_touch > 0:
            idx = min(5, num_rung_touch)
            touchNRung[idx] += 1
    touchNRungTime = touchNRung * thinning_factor
    touchNRungProp = touchNRungTime / (end - start)
    return touchNRungTime, touchNRungProp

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

def uturn_spliter(uturn_cross, verbose = 1):
    touched = overlap_merging(flatten(uturn_cross["touch_interval_0x5A"] + uturn_cross["touch_interval_0x5B"]))
    touched = [x for x in touched if x[1]- x[0] > 0.2 * rung_sampling_Hz]
    comb_touch_A = uturn_cross["touch_interval_0x5A"]
    comb_touch_B = uturn_cross["touch_interval_0x5B"]
    return_list = []
    for start_end in touched:
        copied_cd = copy.deepcopy(uturn_cross)
        copied_cd["cross_start"] = start_end[0]
        copied_cd["cross_end"] = start_end[1]
        copied_cd["cross_duration"] = (start_end[1] - start_end[0])/rung_sampling_Hz
        A_touch, B_touch = [], []
        A_touch_num, B_touch_num = 0, 0
        for i in range(10):
            filter_rung_touch = []
            rung_touches = [i]
            for touch in comb_touch_A[i]:
                if is_intersect(touch, start_end):
                    filter_rung_touch.append(touch)
            if len(filter_rung_touch) > 0:
                A_touch_num += 1
            A_touch.append(filter_rung_touch)
        for i in range(10):
            filter_rung_touch = []
            for touch in comb_touch_B[i]:
                if is_intersect(touch, start_end):
                    filter_rung_touch.append(touch)
            if len(filter_rung_touch) > 0:
                B_touch_num += 1
            B_touch.append(filter_rung_touch)
        copied_cd["touch_interval_0x5A"] = A_touch
        copied_cd["touch_interval_0x5B"] = B_touch
        rungLeft_mean = get_mean(A_touch, B_touch, 0, 3)
        rungRight_mean = get_mean(A_touch, B_touch, 6, 10)
        midpoints, rungNumber = all_touch_midpoint(copied_cd)
        x = np.array(midpoints)
        y = np.array(rungNumber)
        N = len(x)
        try:
            lin_coeffs, lin_stats, _, _, _ = np.polyfit(x, y, 1, full=True)
            lin_SSE = lin_stats[0]
            quad_coeffs, quad_stats,  _, _, _ = np.polyfit(x, y, 2, full=True)
            quad_SSE = quad_stats[0]
            lin_AIC = N * np.log(lin_SSE/N) + 5*2 # lin_stats[0] is SSE
            quad_AIC = N * np.log(quad_SSE/N) + 5*3
        except:
            continue # weird cross, throw away
        if (lin_SSE < quad_SSE + 2) or (copied_cd["cross_duration"] < 3): # lin_AIC < quad_AIC: # linear fit better than quadratic fit, need to change annotation
            if rungRight_mean == -1 or rungLeft_mean == -1:
                continue # weird cross, throw away
            if rungLeft_mean > rungRight_mean:
                copied_cd['direction'] = "right_to_left"
            else:
                copied_cd['direction'] = "left_to_right"
        if A_touch_num > 2 and B_touch_num > 2:
            return_list.append(copied_cd)
    if len(return_list) > 1 and verbose:
        print(f"splitting a uturn into {len(return_list)}")
    if len(return_list) > 2 and verbose:
        return []
        print(touched)
        for c in return_list:
            print(c)
        filled_arr, num_samples, num_rungs, tmin = gen_rungTouch_image_arr(comb_touch_A, comb_touch_B, 500)
        gen_graph(filled_arr, num_samples, num_rungs, tmin, uturn_cross, stero_strides = get_sterotypic_stride(comb_touch_A, comb_touch_B))
    return return_list

def non_empty_list_count(list_of_list):
    return sum(1 for l in list_of_list if len(l) > 0)

def get_cross_duration(cd):
    all_touches = flatten(cd["touch_interval_0x5A"] + cd["touch_interval_0x5B"])
    on_ladder = overlap_merging(all_touches)
    reliable_cross_duration = max([x[1]-x[0] for x in on_ladder])
    return reliable_cross_duration

def has_long_two_rung(cd, sample_gap = 10):
    cur_s = cd["cross_start"]
    cur_e = cd["cross_end"]
    start_streak, end_streak = None, None
    longest_clean_streak = 0
    current_streaks = {}
    while cur_s + 2 * sample_gap < cur_e: # calculate center of mass for every 50ms, 20 times per second
        A_touched_rungNumb, A_interval = get_rungNum_touch_v2((cur_s, cur_s + sample_gap), cd["touch_interval_0x5A"], "A")
        B_touched_rungNumb, B_interval = get_rungNum_touch_v2((cur_s, cur_s + sample_gap), cd["touch_interval_0x5B"], "B")
        cur_touched = set(A_touched_rungNumb + B_touched_rungNumb)

        next_A_touched_rungNumb, next_A_interval = get_rungNum_touch_v2((cur_s, cur_s + sample_gap), cd["touch_interval_0x5A"], "A")
        next_B_touched_rungNumb, next_B_interval = get_rungNum_touch_v2((cur_s, cur_s + sample_gap), cd["touch_interval_0x5B"], "B")
        nxt_touched = set(next_A_touched_rungNumb + next_B_touched_rungNumb)

        common_elements = cur_touched.intersection(nxt_touched)
        # Generate all possible pairs of 2 rungs
        pairs = {(x, y) for x in common_elements for y in common_elements if x < y}

        # Update streaks for pairs that persist
        next_streaks = {}
        for pair in pairs:
            # want the two rung period to be exclusively 2 rung for more than a third of the time (don't want 3/4 rung touches)
            is_clean = (nxt_touched == set(pair))
            # Update the streak count and clean count
            if pair in current_streaks:
                streak_length, clean_count, pair_interval = current_streaks[pair]
                next_streaks[pair] = (streak_length + 1, clean_count + is_clean, pair_interval)
            else:
                pair_idx = [i for i, x in enumerate(A_touched_rungNumb + B_touched_rungNumb) if x in pair]
                pair_intervals = [(A_interval + B_interval)[i] for i in pair_idx]
                pair_start = min([x[0] for x in pair_intervals])
                pair_end = max([x[1] for x in pair_intervals])
                next_streaks[pair] = (1, int(is_clean), (pair_start, pair_end))
            streak_length, clean_count, pair_interval = next_streaks[pair]
            # check less than 1/3 time my two rung touch streak is contaminated with other elements 
            if clean_count > streak_length / 2:
                if streak_length > longest_clean_streak:
                    longest_clean_streak = streak_length
                    start_streak = pair_interval[0]
                    end_streak = pair_interval[1]
        current_streaks = next_streaks
        cur_s += sample_gap
    # compansate for that missed first set
    longest_clean_streak += 1
    long_touch_ms = sample_gap * longest_clean_streak
    long_touch_prop = long_touch_ms/(cd["cross_end"] - cd["cross_start"])
    if long_touch_prop > 0.2:
        if abs(cd["cross_end"] - end_streak) < 50:
            long_touch_pos, lt_code = "end_two_rung", 3
        elif abs(cd["cross_start"] - start_streak) < 50:
            long_touch_pos, lt_code = "start_two_rung", 1
        else:
            long_touch_pos, lt_code = "middle_two_rung", 2
        return long_touch_ms, long_touch_prop, long_touch_pos, lt_code
    else:
        return -1, -1, -1, 0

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
    A_touched_rungNumb = get_rungNum_touch((start, end), cd["touch_interval_0x5A"])
    B_touched_rungNumb = get_rungNum_touch((start, end), cd["touch_interval_0x5B"])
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
    
def has_long_two_rung_v2(cd, sample_gap = 10):
    cur_s = cd["cross_start"]
    cur_e = cd["cross_end"]
    start_streak, end_streak = None, None
    longest_streak = 0
    ls_clean_count = 0
    current_streaks = {}
    while cur_s + 2 * sample_gap < cur_e:
        A_touched_rungNumb, A_interval = get_rungNum_touch_v2((cur_s, cur_s + sample_gap), cd["touch_interval_0x5A"], "A")
        B_touched_rungNumb, B_interval = get_rungNum_touch_v2((cur_s, cur_s + sample_gap), cd["touch_interval_0x5B"], "B")
        cur_touched = set(A_touched_rungNumb + B_touched_rungNumb)

        next_A_touched_rungNumb, next_A_interval = get_rungNum_touch_v2((cur_s, cur_s + sample_gap), cd["touch_interval_0x5A"], "A")
        next_B_touched_rungNumb, next_B_interval = get_rungNum_touch_v2((cur_s, cur_s + sample_gap), cd["touch_interval_0x5B"], "B")
        nxt_touched = set(next_A_touched_rungNumb + next_B_touched_rungNumb)

        common_elements = cur_touched.intersection(nxt_touched)
        # Generate all possible pairs of 2 rungs
        pairs = {(x, y) for x in common_elements for y in common_elements if x < y}

        # Update streaks for pairs that persist
        next_streaks = {}
        for pair in pairs:
            # want the two rung period to be exclusively 2 rung for more than a third of the time (don't want 3/4 rung touches)
            is_clean = (nxt_touched == set(pair))
            # Update the streak count and clean count
            if pair in current_streaks:
                streak_length, clean_count, pair_interval = current_streaks[pair]
                next_streaks[pair] = (streak_length + 1, clean_count + is_clean, pair_interval)
            else:
                pair_idx = [i for i, x in enumerate(A_touched_rungNumb + B_touched_rungNumb) if x in pair]
                pair_intervals = [(A_interval + B_interval)[i] for i in pair_idx]
                pair_start = min([x[0] for x in pair_intervals])
                pair_end = max([x[1] for x in pair_intervals])
                next_streaks[pair] = (1, int(is_clean), (pair_start, pair_end))
            streak_length, clean_count, pair_interval = next_streaks[pair]
            if streak_length > longest_streak:
                longest_streak = streak_length
                ls_clean_count = clean_count
                start_streak = pair_interval[0]
                end_streak = pair_interval[1]           
        current_streaks = next_streaks
        cur_s += sample_gap
    # compansate for that missed first set
    longest_streak += 1
    long_touch_ms = sample_gap * longest_streak
    long_touch_prop = long_touch_ms/(cd["cross_end"] - cd["cross_start"])
    clean_prop = ls_clean_count / longest_streak
    dist_to_start = abs(cd["cross_start"] - start_streak)
    dist_to_end = abs(cd["cross_end"] - end_streak)
    return long_touch_ms, long_touch_prop, clean_prop, dist_to_start, dist_to_end

def get_purposeful(cd, cross_duration_thsd, touch_std_thsd):
    if cd["onladder_duration"] < cross_duration_thsd and cd["touch_covariance"] < touch_std_thsd:
        return 1
    else:
        return 0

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
    sideA, sideB = cross_dict["touch_interval_0x5A"], cross_dict["touch_interval_0x5B"]
    left_to_right = True if "left_to_right" in cross_dict["direction"] else False
    baseA_offset = side_offset_helper(sideA, sideB, left_to_right)
    baseB_offset = side_offset_helper(sideB, sideA, left_to_right)
    return baseA_offset, baseB_offset

def get_longest_touch(cd):
    touches = flatten(cd["touch_interval_0x5A"] + cd["touch_interval_0x5B"])
    touch_times = [x[1] - x[0] for x in touches]
    return max(touch_times)

def gen_graph_less(filled_arr, num_samples, num_rungs, tmin, cd, buffer = 500):
    fig, ax = plt.subplots(ncols=1, nrows=1, figsize = [4,4])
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
        labels = ['A side', 'B side']
    ax.legend(handles, labels, loc='center left', bbox_to_anchor=(1, 0.5), frameon=False)
    sns.despine()
    plt.tick_params(axis='both', which='major', labelsize=12)
    plt.tight_layout()

def inspect_cross_less(all_crosses, idx):
    cd = all_crosses[idx]
    touch_A = cd['touch_interval_0x5A']
    touch_B = cd['touch_interval_0x5B']
    filled_arr, num_samples, num_rungs, tmin = gen_rungTouch_image_arr(touch_A, touch_B, 500)
    gen_graph_less(filled_arr, num_samples, num_rungs, tmin, cd)