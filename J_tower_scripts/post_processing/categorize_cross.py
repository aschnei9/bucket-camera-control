import numpy as np
import pandas as pd
import pickle
from post_pro_utils import *

def get_center_of_mass(rungTouched):
    if len(rungTouched) == 0:
        return -1
    return sum(rungTouched)/len(rungTouched)

def get_rungNum_touch(target_interval, rungTouch_intervals):
    rungTouched = []
    for i, rungTouch_list in enumerate(rungTouch_intervals):
        if rungTouch_list:
            for interval in rungTouch_list:
                if is_intersect(interval, target_interval):
                    rungTouched.append(i)
                    break
    return rungTouched

def centerOfMass_velocity(cross_dict, sample_gap = 50, move_threshold = 0.5):
    center_of_mess_record = []
    curr_start = cross_dict["cross_start"]
    curr_end = cross_dict["cross_start"] + sample_gap # calculate center of mass for every 50ms, 20 times per second
    while curr_end < cross_dict["cross_end"]:
        A_touched_rungNumb = get_rungNum_touch((curr_start, curr_end), cross_dict["touch_interval_0x5A"])
        B_touched_rungNumb = get_rungNum_touch((curr_start, curr_end), cross_dict["touch_interval_0x5B"])
        CoM = get_center_of_mass(A_touched_rungNumb + B_touched_rungNumb)
        center_of_mess_record.append(round(CoM, 2))
        curr_start += sample_gap
        curr_end += sample_gap
    window_size = len(center_of_mess_record) // 3
    stopped = False
    for i in range(len(center_of_mess_record) - window_size + 1):
        window_start = center_of_mess_record[i]
        window_end = center_of_mess_record[i + window_size - 1]
        if abs(window_end - window_start) < move_threshold:
            stopped = True
            break
    return stopped, center_of_mess_record

def calculate_step_durations(cross_dict):
    durations_A = [x[1] - x[0] for x in flatten(cross_dict["touch_interval_0x5A"])]
    durations_B = [x[1] - x[0] for x in flatten(cross_dict["touch_interval_0x5B"])]
    return durations_A, durations_B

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

# # Example data
# touch_interval_0x5A = [[], [(6503, 6954)], [], [], [(6862, 7262)], [], [], [(7186, 7560)], [], []]
# touch_interval_0x5B = [[], [], [(6646, 7064)], [], [], [(7006, 7385)], [], [], [(7300, 7749)], []]

def get_std_list(cross_dict, cross_to_two_side_func, round_up = 2):
    sideA_stats, sideB_stats = cross_to_two_side_func(cross_dict)
    std_list = []
    for stats in [sideA_stats, sideB_stats, sideA_stats + sideB_stats]:
        if len(stats) < 2:
            std_list.append(-1)
        else:
            std_list.append(round(np.std(stats), round_up))
    return std_list

rungTouch_obj_file = '/media/bs001r/watchtower_tmp/cage1/rungTouch_objs/rungTouch_cage1_2024-08-31_19-02-30_To_2024-08-31_19-32-30.pkl'

file_base = "/media/bs001r/watchtower_tmp"
cage = "cage1" # cage1, cage2, or cage3
rungTouch_obj_files = glob.glob(f"{file_base}/{cage}/rungTouch_objs/*.pkl")
done = set()
out_df = []

for rungTouch_obj_file in rungTouch_obj_files:
    with open(rungTouch_obj_file, 'rb') as f:
        rungTouch_obj = pickle.load(f)
    obj_start_time=rungTouch_obj["start_date_time"]
    for cd in rungTouch_obj["valid_crosses"]:
        c_dur = cd["cross_duration"]
        basics = [obj_start_time, cd["cross_start"], cd["cross_end"], c_dur]
        if c_dur < 0.3 or c_dur > 60 or " ".join(map(str, basics)) in done:
            continue
        done.add(" ".join(map(str, basics)))
        durations_stds = get_std_list(cd, calculate_step_durations)
        offsets_stds = get_std_list(cd, calculate_side_offset)
        stopped, center_of_mess_record = centerOfMass_velocity(cd)
        row = basics + [stopped, " ".join(map(str, center_of_mess_record))]
        row += durations_stds
        row += offsets_stds
        out_df.append(row)

cross_category_df = pd.DataFrame(out_df)
cols = ['rungTouch_obj_start', 'cross_start', 'cross_end', 'cross_duration',
        'stop', 'centerOfMassRecord',
        'stepDuration_std_sideA', 'stepDuration_std_sideB', 'stepDuration_std_both',
        'stepOffset_std_sideA', 'stepOffset_std_sideB', 'stepOffset_std_both']
cross_category_df.columns = cols