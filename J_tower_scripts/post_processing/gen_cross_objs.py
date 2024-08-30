from post_pro_utils import *
from datetime import datetime, timedelta
import numpy as np
import pickle
import sys

root, video_path, video_ts_path, ladder_csv_prefix = None, None, None, None # needs to know which cage

def initialized_variables(cage):
    global root, video_path, video_ts_path, ladder_csv_prefix
    root = f"/media/bs001r/watchtower_tmp/{cage}"
    camear1_vid_path = f"{root}/camera1/videos"
    camera1_ts_path = f"{root}/camera1/video_timestamps"
    camera2_vid_path = f"{root}/camera2/videos"
    camera2_ts_path = f"{root}/camera2/video_timestamps"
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

def get_rungTouch_interval(decimal_list, start_time = 0):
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
    out_intervals = []
    for rung in touch_intervals:
        out_intervals.append([x for x in rung if x[1] - x[0] < 60 * rung_sampling_Hz]) # if a rung is touch for more than a minute, it's not likely to be a mouse touching it
    return out_intervals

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

def get_start_index_of_value(array, val):
    start_indices = []
    for i in range(1, len(array)):
        if array[i] == val and array[i-1] != val:
            start_indices.append(i)
    return start_indices

def overlap_merging(list_of_tuples, grace_value = 0):
    sorted_list = sorted(list_of_tuples, key=lambda x: x[0])
    merged_list = []
    for start, end in sorted_list:
        if not merged_list or start > merged_list[-1][1] + grace_value:
            merged_list.append((start, end))
        else:
            merged_list[-1] = (merged_list[-1][0], max(merged_list[-1][1], end))
    return(merged_list)

def get_closest_before(list_of_tuples, val):
    tuples_before = [x for x in list_of_tuples if x[0] < val]
    if not tuples_before:
        return False
    else:
        return min(tuples_before, key=lambda x: val - x[0])

def get_closest_after(list_of_tuples, val):
    tuples_after = [x for x in list_of_tuples if x[1] > val]
    if not tuples_after:
        return False
    else:
        return min(tuples_after, key=lambda x: x[1] - val)

def is_intersect(interval1, interval2):
    start1, end1 = interval1
    start2, end2 = interval2
    return start1 <= end2 and end1 >= start2

def get_onLadder_interval_during_beamBreak(beam_interval, edge_touch_interval):
    start, end = beam_interval
    # touch_interval has a length of 4 (each list is for 4 rungs in an edge)
    touches_during_beam = [ti for ti in flatten(edge_touch_interval) # ti: touch interval
                            if is_intersect(beam_interval, ti)]
    onLadder_during_beam = overlap_merging(touches_during_beam)
    return onLadder_during_beam

def jitter_free_TI(rungTouch_arr, start, end, side = "0x5A", grace = 50): # TI: touch interval
    ''' assumes that an animal cannot touch -> lift -> touch again in less than 50 milli seconds'''
    ten_rung_touch = get_rungTouch_interval(rungTouch_arr[f"touch_{side}"][start:end], start_time = start)
    merged_touch = [overlap_merging(x, grace_value=grace) for x in ten_rung_touch]
    return(merged_touch)

def get_valid_crosses_range(rungTouch_arr, save_obj):
    all_touches = save_obj['touch_interval_0x5A'] + save_obj['touch_interval_0x5B']
    # get the range for all time of left, middle, right beam broken
    l_beam, m_beam, r_beam = [overlap_merging(find_ranges(rungTouch_arr[x]), grace_value = 1000) for x in ['beam_left', 'beam_middle', 'beam_right']]
    valid_crosses = []
    for middle_beam_broken in m_beam:
        m_broke_start, m_broke_end = middle_beam_broken
        if valid_crosses:
            last_cross = valid_crosses[-1]
            if last_cross["cross_end"] > m_broke_start:
                ''' The end of last cross is later than this middle beam break, that means:
                The mouse triggered middle beam multiple times in a cross. For example,
                went under the ladder, went back and forth, tail block the middle beam after he passed '''
                last_cross["middle_beam_broken"].append(middle_beam_broken)
                continue
        l_beam_before = get_closest_before(l_beam, m_broke_start) # starts earlier than middle beam
        r_beam_before = get_closest_before(r_beam, m_broke_start)
        l_beam_after = get_closest_after(l_beam, m_broke_end) # ends later than middle beam
        r_beam_after = get_closest_after(r_beam, m_broke_end)
        cd={"middle_beam_broken" : [middle_beam_broken], # cd for cross dictionary
            "left_beam_broken_before" : l_beam_before,
            "right_beam_broken_before" : r_beam_before,
            "left_beam_broken_after" : l_beam_after,
            "right_beam_broken_after" : r_beam_after,
        }
        direction, enter_right, exit_right = "error", "error", "error"
        if (l_beam_before or r_beam_before) and (l_beam_after, r_beam_after):
            # for before the broken middle beam
            if l_beam_before and (not r_beam_before):
                enter_right = False
            elif (not l_beam_before) and r_beam_before:
                enter_right = True
            else:
                enter_right = (l_beam_before[0] < r_beam_before[0])
            # after the broken middle beam
            if l_beam_after and (not r_beam_after):
                exit_right = False
            elif (not l_beam_after) and r_beam_after:
                exit_right = True
            else:
                exit_right = (l_beam_after[0] > r_beam_after[0])
        if enter_right == "error" or exit_right == "error":
            print(f"cross spam between 2 digital files, skip: {enter_right}, {exit_right}, {direction}")
            continue
        if not enter_right and exit_right:
            direction = "left_to_right"
        elif enter_right and not exit_right:
            direction = "right_to_left"
        elif not enter_right and not exit_right:
            direction = "left_enter_uturn"
        elif enter_right and exit_right:
            direction = "right_enter_uturn"
        else:
            print(f"this cross is wrong, middle beam broke at {middle_beam_broken}")
            print(f'enter {"right" if enter_right else "left"}; exit {"right" if exit_right else "left"}')
            continue
        side_beam_pre = r_beam_before if enter_right else l_beam_before
        side_beam_post = r_beam_after if exit_right else l_beam_after
        onLadder_during_pre_beam = get_onLadder_interval_during_beamBreak(side_beam_pre, all_touches)
        onLadder_during_post_beam = get_onLadder_interval_during_beamBreak(side_beam_post, all_touches)
        if onLadder_during_pre_beam:
            cd["cross_start"] = onLadder_during_pre_beam[-1][0] if enter_right != exit_right else onLadder_during_pre_beam[0][0] # things are different in a u-turn situation
        else:
            cd["cross_start"] = side_beam_pre[0]
        if onLadder_during_post_beam:
            cd["cross_end"] = onLadder_during_post_beam[0][1] if enter_right != exit_right else onLadder_during_post_beam[-1][1]
        else:
            cd["cross_end"] = side_beam_post[0]
        err_msg = ''
        if (not onLadder_during_pre_beam) and (not onLadder_during_post_beam):
            err_msg += "error1_NoPreOrPostEdgeTouch_"
        elif not onLadder_during_pre_beam:
            err_msg += "error2_NoPreEdgeTouch_"
        elif not onLadder_during_post_beam:
            err_msg += "error3_NoPostEdgeTouch_"
        if cd["cross_end"] > side_beam_post[-1]:
            cd["cross_end"] = side_beam_post[-1]
            err_msg += "error4_TouchEndsAfterBeam_"
        if cd["cross_start"] < side_beam_pre[0]:
            cd["cross_start"] = side_beam_pre[0]
            err_msg += "error5_TouchStartsBeforeBeam_"
        if len(onLadder_during_pre_beam) == 0:
            cd["direction"] = f"error1_NoPreEdgeTouch_{direction}"
            cd["cross_start"] = side_beam_pre[0]
        cd["direction"] = f"{err_msg}{direction}"
        cd["cross_duration"] = (cd["cross_end"] - cd["cross_start"])/rung_sampling_Hz
        cd["touch_interval_0x5A"] = jitter_free_TI(rungTouch_arr, cd["cross_start"], cd["cross_end"] + 1, side = "0x5A")
        cd["touch_interval_0x5B"] = jitter_free_TI(rungTouch_arr, cd["cross_start"], cd["cross_end"] + 1, side = "0x5B")
        valid_crosses.append(cd)
    return valid_crosses

def get_frame_file_range(timestamp_csvs):
    start_end_dict = {} # filename : (start, end)
    for timestamp_csv in timestamp_csvs:
        ts = read_csv(timestamp_csv)[1:]
        start_end = (int(ts[0][2]), int(ts[-1][2]))
        start_end_dict[timestamp_csv] = start_end
    return start_end_dict

def find_frame_in_video(frame_num, videofile_start_end):
    vidfile_str = ''
    for filename, start_end in videofile_start_end.items():
        vidfile_str = vidfile_str + filename.split('/')[-1] + ' '
        start_frame, end_frame = start_end
        if start_frame <= frame_num and frame_num <= end_frame:
            # return the relative frame number in that video file
            return (frame_num - start_frame, filename)
    return (-33, f"{frame_cant_find_err} {vidfile_str}") # error code

def fill_video_attribute(cam, videofile_start_end, c_dict, rungTouch_arr):
    global_frame_start = rungTouch_arr[f"frame_{cam}"][c_dict["cross_start"]]
    global_frame_end = rungTouch_arr[f"frame_{cam}"][c_dict["cross_end"]]
    c_dict[f"frame_start_end_{cam}"] = (global_frame_start, global_frame_end)
    s_frame_idx, s_filename = find_frame_in_video(global_frame_start, videofile_start_end)
    e_frame_idx, e_filename = find_frame_in_video(global_frame_end, videofile_start_end)
    if frame_cant_find_err in s_filename or frame_cant_find_err in s_filename:
        return c_dict
    if s_filename == e_filename:
        c_dict[f"video_files_{cam}"] = [s_filename]
        c_dict[f"inVideo_frame_start_end_{cam}"] = [(s_frame_idx, e_frame_idx)]
    else:
        c_dict[f"video_files_{cam}"] = [s_filename, e_filename]
        s_video_last_frame = videofile_start_end[s_filename][1]
        c_dict[f"inVideo_frame_start_end_{cam}"] = [(s_frame_idx, s_video_last_frame), (1, e_frame_idx)]
    return c_dict

cage = "cage2"
rungTouch_file= f"/media/bs001r/watchtower_tmp/{cage}/touch_digital/cage2-ladder_startAt_2024-08-26_01-34-21_digital.csv"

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
        "videos_0x5B" : False,
        "videos_0x5A" : False,
        "touch_interval_0x5A" : get_rungTouch_interval(rungTouch_arr["touch_0x5A"]),
        "touch_interval_0x5B" : get_rungTouch_interval(rungTouch_arr["touch_0x5B"]),
        "start_date_time": start_datetime,
        "end_date_time": end_datetime,
        "valid_crosses" : [] # a list of cross dictionaries
        }
    # print(save_obj["touch_interval_0x5A"], "\n\n\n", save_obj["touch_interval_0x5B"])
    for camera, side in zip(["camera1", "camera2"], ["videos_0x5B", "videos_0x5A"]):
        timestamps_files_times = find_video_timestamps(f"{root}/{camera}_video_timestamps", start_time)
        if timestamps_files_times:
            sync_missing, rungTouch_arr = align_to_videos(rungTouch_arr, timestamps_files_times, camera)
            save_obj[side] = "sync_missing" if sync_missing else [x[0] for x in timestamps_files_times] # save only the filename
    for info_tuple in [("touch_0x5A", num_rungs), ("touch_0x5B", num_rungs),
                        ("beam_state", 3), ("light_state", 1), ("sync_signal", 1)]:
        device, num_sensors = info_tuple
        save_obj[f"{device}_activate_seconds"] = get_activate_time(rungTouch_arr, device, num_sensors)
    valid_cross_dicts = get_valid_crosses_range(rungTouch_arr, save_obj)
    camera1_frame_file_range = get_frame_file_range(save_obj['videos_0x5B']) if save_obj['videos_0x5B'] else None
    camera2_frame_file_range = get_frame_file_range(save_obj['videos_0x5A']) if save_obj['videos_0x5A'] else None
    for cross_dict in valid_cross_dicts:
        cross_dict['rungTouch_obj_start'] = start_str
        if cross_dict['cross_duration'] > 120:
            print(f"cross over 2 mins, very unlikely")
            print(cross_dict)
        if save_obj['videos_0x5B']:
            cross_dict = fill_video_attribute("camera1", camera1_frame_file_range, cross_dict, rungTouch_arr)
        if save_obj['videos_0x5A']:
            cross_dict = fill_video_attribute("camera2", camera2_frame_file_range, cross_dict, rungTouch_arr)
        save_obj["valid_crosses"].append(cross_dict)
    obj_fname = f"{root}/cross_clips/rungTouch_{cage}_{start_str}_To_{end_str}.pkl"
    with open(obj_fname, 'wb') as f:
        pickle.dump(save_obj, f)
    print(f"{obj_fname} has {len(save_obj['valid_crosses'])} crosses. Successfully written!")
    return obj_fname, save_obj

# obj_fname, save_obj = generate_cross_obj(rungTouch_file, cage)
