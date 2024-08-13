from post_processing_utils import *
from datetime import datetime, timedelta
import numpy as np

num_rungs = 10
time = "2024-08-12_14-06-55"
rungTouch_file = f"{ladder_csv_prefix}{time}{ladder_csv_postfix}"

def get_start_end_datetime(rungTouch_file):
    start_time = rungTouch_file.strip(ladder_csv_prefix).strip(ladder_csv_postfix)
    start_datetime = datetime.strptime(start_time, "%Y-%m-%d_%H-%M-%S")
    end_datetime = start_datetime + timedelta(minutes=30)
    return start_datetime, end_datetime

def get_mean(phase_touches, antiphase_touches, s_idx, e_idx):
    all_touch_tuples = flatten(phase_touches[s_idx:e_idx] + antiphase_touches[s_idx:e_idx])
    total = sum([x[0] + x[1] for x in all_touch_tuples])
    count = len(all_touch_tuples) * 2
    if count == 0:
        return -1
    return total/count

def get_touch_direction(phase_touches, antiphase_touches):
    rungLeft_mean = get_mean(phase_touches, antiphase_touches, 0, 4)
    rungRight_mean = get_mean(phase_touches, antiphase_touches, 6, 10)
    if rungRight_mean == -1:
        print("rungRight_mean is -1, something is wrong")
        return -1
    if rungLeft_mean == -1:
        print("rungLeft_mean is -1, something is wrong")
        return -1
    if rungLeft_mean < rungRight_mean:
        print("left to right!!!")
        return 1
    else:
        print("right to left")
        return 0

import numpy as np
def get_rungTouch_interval(decimal_list):
    # first, revert the decimal representation of 10 rung touch back to binary
    # It's a 10 rung * number of samples 2D list
    recovered_touch = np.zeros((num_rungs, len(decimal_list)))
    for i, touch in enumerate(decimal_list):
        if touch > (2 ** num_rungs + 1): # at the beginning of each recording, the SDA communication gives out big numbers, ignore it
            continue
        binary_rep = f'{touch:0{num_rungs}b}'
        for j in range(num_rungs):
            if binary_rep[num_rungs - j - 1] == '1': # 0000000001 means rung 1 was touch, need to revert it
                recovered_touch[j][i] = 1
    # now get the inverval of touch for each rung
    touch_intervals = [range_grouping(rung) for rung in recovered_touch]
    return touch_intervals

def generate_cross_obj(rungTouch_file):
    start_datetime, end_datetime = get_start_end_datetime(rungTouch_file)
    rungTouch_noFrames = create_align_matrix(rungTouch_file)
    start_str = start_datetime.strftime('%Y-%m-%d_%H-%M-%S')
    end_str = end_datetime.strftime('%Y-%m-%d_%H-%M-%S')
    save_obj = {
        "video_0x5B_exist" : False,
        "video_0x5A_exist" : False,
        "start_date_time": start_datetime,
        "end_date_time": end_datetime,
        "valid_crosses" : [] # a list of cross dictionaries
        }
    camera_timestamps = find_files_within_time_range(video_ts_path, time)
    assert len(camera_timestamps) <= 2, "I have too much videos: {camera_timestamps}, \n I should only have 2"
    for c in camera_timestamps:
        if "camera1" in c:
            save_obj["video_0x5B_exist"] = True
        if "camear2" in c:
            save_obj["video_0x5A_exist"] = True
    for info_tuple in [("touch_0x5A", num_rungs), ("touch_0x5B", num_rungs),
                       ("beam_state", 3), ("light_state", 1), ("sync_signal", 1)]:
        device, num_sensors = info_tuple
        save_obj[f"{device}_activate_seconds"] = get_activate_time(rungTouch_noFrames, device, num_sensors)
    valid_cross_interval = get_valid_crosses(rungTouch_noFrames)
    for cross in valid_cross_interval:
        s, e = cross # start, end
        touch_interval_0x5A = get_rungTouch_interval(rungTouch_noFrames["touch_0x5A"][s:e])
        touch_interval_0x5B = get_rungTouch_interval(rungTouch_noFrames["touch_0x5B"][s:e])
        cross_dict = {
            "air_cross" : False,
            "touch_inverval_0x5A" : touch_interval_0x5A,
            "touch_inverval_0x5A" : touch_interval_0x5B,
            # 0: mouse went from left to right
            # 1: mouse went from right to left
            "left_to_right" : get_touch_direction(touch_interval_0x5A, touch_interval_0x5B),
            "cross_start_time": start_datetime + timedelta(seconds=cross[0]/rung_sampling_Hz),
            "cross_duration": (cross[1] - cross[0])/rung_sampling_Hz # unit: seconds
        }
        save_obj["valid_crosses"].append(cross_dict)
    return save_obj
    save_obj["valid_crosses"] = get_valid_crosses(save_obj)
    obj_fname = f'demultiplexed_rungTouch_objs/demultiplexed_rungTouch_{cage_name}_{start_str}_To_{end_str}.pkl'
    with open(obj_fname, 'wb') as f:
        pickle.dump(save_obj, f)