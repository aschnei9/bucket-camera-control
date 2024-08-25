from legacy.post_processing_utils import *
from datetime import datetime, timedelta
import numpy as np
import pickle

root, video_path, video_ts_path, ladder_csv_prefix = None, None, None, None # needs to know which cage

def initialized_variables(cage):
    global root, video_path, video_ts_path, ladder_csv_prefix
    root = f"/media/bs001r/watchtower_tmp/{cage}"
    video_path = f"{root}/videos"
    video_ts_path = f"{root}/video_timestamps"
    ladder_csv_prefix = f"{root}/touch_digital/{cage}-ladder_startAt_"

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

def get_rungTouch_interval(decimal_list, start_time):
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
    touch_intervals = [find_ranges(rung, offset=start_time) for rung in recovered_touch]
    return touch_intervals

def find_cross_gap(touch_interval_0x5A, touch_interval_0x5B):
    # air crosses are only calculated in the middle 6 rungs
    flattened_intervals = flatten(touch_interval_0x5A[3:7] + touch_interval_0x5B[3:7])
    flattened_intervals.sort(key=lambda x: x[0])
    previous_end = None
    gaps = []
    for start, end in flattened_intervals:
        if previous_end is not None and start > previous_end:
            gaps.append((previous_end, start))  # Found a gap
        previous_end = max(previous_end, end) if previous_end is not None else end
    if gaps:
        return gaps
    else:
        return False

def generate_cross_obj(rungTouch_file, cage):
    initialized_variables(cage)
    rungTouch_arr = create_align_matrix(rungTouch_file)
    start_time = rungTouch_file.replace(ladder_csv_prefix, "").replace(ladder_csv_postfix, "")
    start_datetime = datetime.strptime(start_time, "%Y-%m-%d_%H-%M-%S")
    time_past = round( len(rungTouch_arr['sample_idx']) / rung_sampling_Hz )
    end_datetime = start_datetime + timedelta(seconds=time_past)
    start_str = start_datetime.strftime('%Y-%m-%d_%H-%M-%S')
    end_str = end_datetime.strftime('%Y-%m-%d_%H-%M-%S')
    save_obj = {
        "video_0x5B_exist" : False,
        "video_0x5A_exist" : False,
        "start_date_time": start_datetime,
        "end_date_time": end_datetime,
        "valid_crosses" : [] # a list of cross dictionaries
        }
    camera_timestamps = find_files_within_time_range(video_ts_path, start_time)
    print(camera_timestamps)
    assert len(camera_timestamps) <= 2, f"I have too much videos: {camera_timestamps}, \n I should only have 2"
    for ts in camera_timestamps:
        ts_full_path = f"{video_ts_path}/{ts}"
        for camera, side in zip(["camera1", "camera2"], ["video_0x5B_exist", "video_0x5A_exist"]):
            if camera in ts:
                sync_missing, rungTouch_arr = align_to_video(rungTouch_arr, rungTouch_file, ts_full_path, camera)
                if sync_missing:
                    save_obj[side] = "sync_missing"
                else:
                    save_obj[side] = ts_full_path
    for info_tuple in [("touch_0x5A", num_rungs), ("touch_0x5B", num_rungs),
                       ("beam_state", 3), ("light_state", 1), ("sync_signal", 1)]:
        device, num_sensors = info_tuple
        save_obj[f"{device}_activate_seconds"] = get_activate_time(rungTouch_arr, device, num_sensors)
    valid_cross_interval = get_valid_crosses(rungTouch_arr)
    for cross in valid_cross_interval:
        s, e = cross # start, end
        touch_interval_0x5A = get_rungTouch_interval(rungTouch_arr["touch_0x5A"][s:e], s)
        touch_interval_0x5B = get_rungTouch_interval(rungTouch_arr["touch_0x5B"][s:e], s)
        cross_dict = {"cross" : cross,
            "air_cross" : find_cross_gap(touch_interval_0x5A, touch_interval_0x5B), ## very very unreliable
            "touch_interval_0x5A" : touch_interval_0x5A,
            "touch_interval_0x5B" : touch_interval_0x5B,
            "camera1_frame_start" : -1, "camera1_frame_end" : -1,
            "camera2_frame_start" : -1, "camera2_frame_end" : -1,
            # 0: mouse went from left to right
            # 1: mouse went from right to left
            "left_to_right" : get_touch_direction(touch_interval_0x5A, touch_interval_0x5B),
            "cross_start_time": start_datetime + timedelta(seconds=cross[0]/rung_sampling_Hz),
            "cross_duration": (cross[1] - cross[0])/rung_sampling_Hz # unit: seconds
        }
        if save_obj['video_0x5B_exist']:
            cross_dict["camera1_frame_start"] = rungTouch_arr["frame_camera1"][s]
            cross_dict["camera1_frame_end"] = rungTouch_arr["frame_camera1"][e]
        if save_obj['video_0x5A_exist']:
            cross_dict["camera2_frame_start"] = rungTouch_arr["frame_camera2"][s]
            cross_dict["camera2_frame_end"] = rungTouch_arr["frame_camera2"][e]
        save_obj["valid_crosses"].append(cross_dict)
    obj_fname = f"{root}/cross_clips/rungTouch_{cage}_{start_str}_To_{end_str}.pkl"
    with open(obj_fname, 'wb') as f:
        pickle.dump(save_obj, f)
    print(f"done generating rungTouch obj of {obj_fname}. It has {len(save_obj['valid_crosses'])} crosses")
    return obj_fname, save_obj

# cage = "cage3"
# obj_fname, tmp = generate_cross_obj(f"/media/bs001r/watchtower_tmp/{cage}/touch_digital/cage3-ladder_startAt_2024-08-14_21-27-59_digital.csv", cage)
