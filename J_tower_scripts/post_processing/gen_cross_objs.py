from post_pro_utils import *
import pandas as pd
import pickle

root, video_path, video_ts_path, ladder_csv_prefix = None, None, None, None # needs to know which animal

def initialized_variables(rungTouch_file, animal):
    global root, video_path, video_ts_path, ladder_csv_prefix
    root = os.path.dirname(os.path.dirname(rungTouch_file))
    ladder_csv_prefix = f"{root}/touch_digital/{animal}-ladder_startAt_"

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

def get_closest_before(list_of_tuples, interval):
    start, end = interval
    tuples_before = [x for x in list_of_tuples if x[0] < start and x[1] < end]
    if not tuples_before:
        return False
    else:
        return max(tuples_before, key=lambda x: x[0])

def get_closest_after(list_of_tuples, interval):
    start, end = interval
    tuples_after = [x for x in list_of_tuples if x[0] > start and x[1] > end]
    if not tuples_after:
        return False
    else:
        return min(tuples_after, key=lambda x: x[0])

def get_onLadder_interval_during_beamBreak(beam_interval, edge_touch_interval):
    if len(beam_interval) != 2:
        print("hey", beam_interval)
    # touch_interval has a length of 4 (each list is for 4 rungs in an edge)
    touches_during_beam = [ti for ti in flatten(edge_touch_interval) # ti: touch interval
                            if is_intersect(beam_interval, ti)]
    onLadder_during_beam = overlap_merging(touches_during_beam)
    return onLadder_during_beam

def get_mean(phase_touches, antiphase_touches, s_idx, e_idx):
    all_touch_tuples = flatten(phase_touches[s_idx:e_idx] + antiphase_touches[s_idx:e_idx])
    total = sum([x[0] + x[1] for x in all_touch_tuples])
    count = len(all_touch_tuples) * 2
    if count == 0:
        return -1
    return total/count

def simple_get_valid_cross(rungTouch_arr, save_obj):
    flat_touches = flatten(save_obj['touch_interval_0x5A'] + save_obj['touch_interval_0x5B'])
    crosses = overlap_merging(flat_touches)
    valid_crosses = []
    for c in crosses:
        start, end = c
        cd={"middle_beam_broken" : [],
            "cross_duration" : (end - start)/rung_sampling_Hz,
            "cross_start" : start,
            "cross_end" : end}
        for middle_beam_break in save_obj["middle_beam_broken_interval"]:
            if is_intersect(c, middle_beam_break):
                cd['middle_beam_broken'].append(middle_beam_break)
        if len(cd['middle_beam_broken']) == 0:
            continue # not a real cross
        if cd["cross_duration"] < 0.1:
            print(f"The duration is too short: {cd['cross_duration']} problematic, skip. \n{cd}")
            continue
        cd["touch_interval_0x5A"] = jitter_free_TI(rungTouch_arr, start, end + 1, side = "0x5A")
        cd["touch_interval_0x5B"] = jitter_free_TI(rungTouch_arr, start, end + 1, side = "0x5B")
        rungLeft_mean = get_mean(cd["touch_interval_0x5A"], cd["touch_interval_0x5B"], 0, 4)
        rungRight_mean = get_mean(cd["touch_interval_0x5A"], cd["touch_interval_0x5B"], 6, 10)
        if rungRight_mean == -1:
            cd['direction'] = "rungRight_mean_is_-1_undecided"
        if rungLeft_mean == -1:
            cd['direction'] = "rungLeft_mean_is_-1_undecided"
        if rungLeft_mean > rungRight_mean:
            cd['direction'] = "right_to_left"
        else:
            cd['direction'] = "left_to_right"
        valid_crosses.append(cd)
    return valid_crosses

def remove_beam_broken_glitch(intervals, threshold = 100): # beam need to be broken for at least 0.1 seconds
    return [x for x in intervals if x[1] - x[0] > threshold]

def touch_during_sample(sample, flat_touches):
    for touch in flat_touches:
        if touch[0] < sample and touch[1] > sample:
            return touch
    return False

def get_valid_crosses_range(rungTouch_arr, save_obj):
    all_touches = save_obj['touch_interval_0x5A'] + save_obj['touch_interval_0x5B']
    flat_touches = flatten(all_touches)
    # get the range for all time of left, middle, right beam broken
    l_beam = save_obj["left_beam_broken_interval"]
    m_beam = save_obj["middle_beam_broken_interval"]
    r_beam = save_obj["right_beam_broken_interval"]
    valid_crosses = []
    for middle_beam_broken in m_beam:
        if valid_crosses:
            last_cross = valid_crosses[-1]
            if last_cross["cross_end"] > middle_beam_broken[0]:
                ''' The end of last cross is later than this middle beam break, that means:
                The mouse triggered middle beam multiple times in a cross. For example,
                went under the ladder, went back and forth, tail block the middle beam after he passed '''
                last_cross["middle_beam_broken"].append(middle_beam_broken)
                continue
        l_beam_before = get_closest_before(l_beam, middle_beam_broken) # starts earlier than middle beam
        r_beam_before = get_closest_before(r_beam, middle_beam_broken)
        l_beam_after = get_closest_after(l_beam, middle_beam_broken) # ends later than middle beam
        r_beam_after = get_closest_after(r_beam, middle_beam_broken)
        if (not l_beam_after and not r_beam_after) or (not l_beam_before and not r_beam_before):
            msg = f"cross spam between 2 digital files, skip. middle beam broken at {middle_beam_broken}\n"
            msg += f"beam broken before: {l_beam_before}, {l_beam_before}\n"
            msg += f"beam broken after: {l_beam_after}, {l_beam_after}\n"
            print(msg)
            continue
        direction, enter_right, exit_right = "error", "error", "error"
        if (l_beam_before or r_beam_before) and (l_beam_after or r_beam_after):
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
            msg = f"this cross is weird. middle beam broken at {middle_beam_broken}\n"
            msg += f"beam broken before: {l_beam_before}, {l_beam_before}\n"
            msg += f"beam broken after: {l_beam_after}, {l_beam_after}\n"
            print(msg)
            print(f'enter_right: {enter_right}; exit_right {exit_right}')
            continue
        if not enter_right and exit_right:
            direction = "left_to_right"
        elif enter_right and not exit_right:
            direction = "right_to_left"
        elif not enter_right and not exit_right:
            direction = "left_enter_uturn"
        elif enter_right and exit_right:
            direction = "right_enter_uturn"
        side_beam_pre = r_beam_before if enter_right else l_beam_before
        side_beam_post = r_beam_after if exit_right else l_beam_after
        onLadder_during_pre_beam = get_onLadder_interval_during_beamBreak(side_beam_pre, all_touches)
        onLadder_during_pre_beam = sorted(onLadder_during_pre_beam, key=lambda x: x[0])
        onLadder_during_post_beam = get_onLadder_interval_during_beamBreak(side_beam_post, all_touches)
        onLadder_during_post_beam = sorted(onLadder_during_post_beam, key=lambda x: x[1])
        err_msg = ''
        if onLadder_during_pre_beam:
            if "uturn" in direction:
                cs = onLadder_during_pre_beam[0][0] # cs: cross start
            else:
                cs = onLadder_during_pre_beam[-1][0]
            if cs < side_beam_pre[0]:
                err_msg += "error1_TouchStartsBeforeBeam_"
                # cs = side_beam_pre[0]
        else:
            err_msg += "error2_NoTouchDuringPreBeam_"
            cs = side_beam_pre[0]
        if onLadder_during_post_beam:
            if "uturn" in direction:
                ce = onLadder_during_post_beam[-1][1] # ce: cross end
            else:
                ce = onLadder_during_post_beam[0][1]
            if ce > side_beam_post[1]:
                # mouse sometimes scretch their hind limb
                correction_count = 0
                while touch_during_sample(ce, flat_touches) and correction_count < 33:
                    correction_count += 1
                    touch_during_ce = touch_during_sample(ce, flat_touches)
                    if touch_during_ce[1] - touch_during_ce[0] < 30 * rung_sampling_Hz:
                        print(f"delaying end at {touch_during_ce}")
                        ce = touch_during_ce[1]
                if ce > side_beam_post[1]:
                    print("giving up correction, giving warning3: TouchEndsAfterBeam")
                    err_msg += "warning3_TouchEndsAfterBeam_" # mouse some times scretch their hind limb
                    # ce = side_beam_post[1]
        else:
            err_msg += "warning4_NoTouchDuringPostBeam_" # mouse often jump from 5,6 rung and directly land on the other side
            ce = side_beam_post[1]
        cd = { # cd : cross dictionary
            "middle_beam_broken" : [middle_beam_broken],
            "left_beam_broken_before" : l_beam_before,
            "right_beam_broken_before" : r_beam_before,
            "left_beam_broken_after" : l_beam_after,
            "right_beam_broken_after" : r_beam_after,
            "direction" : f"{err_msg}{direction}",
            "cross_start" : cs,
            "cross_end" : ce,
            "cross_duration" : (ce - cs)/rung_sampling_Hz
        }
        if cd["cross_duration"] < 0.1:
            print(f"The duration is too short: {cd['cross_duration']} problematic, skip. \n{cd}")
            continue
        cd["touch_interval_0x5A"] = jitter_free_TI(rungTouch_arr, cs, ce + 1, side = "0x5A")
        cd["touch_interval_0x5B"] = jitter_free_TI(rungTouch_arr, cs, ce + 1, side = "0x5B")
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
            # 1 for indexing
            # 1 for sync pulse is record at the end of the frame
            # 1 for frame index start at 1
            relative_frame_num = frame_num - start_frame + 3
            return (relative_frame_num, filename)
    return (-33, f"{frame_cant_find_err} {vidfile_str}") # error code

buf = video_cut_buffer * fps
def fill_video_attribute(cam, videofile_start_end, c_dict, rungTouch_arr):
    assert c_dict["cross_start"] < c_dict["cross_end"], f"Error, cross_end <= cross_start, check:\n{c_dict}"
    ra_in_range = rungTouch_arr[c_dict["cross_start"]:c_dict["cross_end"]]
    global_fs = ra_in_range[f"frame_{cam}"][0] # global frame start
    global_fe = ra_in_range[f"frame_{cam}"][-1] # global frame end
    cut_s = global_fs - buf
    cut_e = global_fe + buf
    ra_in_range = pd.DataFrame(ra_in_range)
    grouped = ra_in_range.groupby(f"frame_{cam}")
    frame_sample_dict = {}
    for frame in grouped.groups:
        samples = grouped.get_group(frame)['sample_idx'].values
        frame_sample_dict[frame] = (samples[0], samples[-1])
    c_dict[f"frame_start_end_{cam}"] = (global_fs, global_fe)
    c_dict[f"cut_start_end_{cam}"] = (cut_s, cut_e)
    c_dict[f'frame_sample_dict_{cam}'] = frame_sample_dict
    s_cut_idx, s_cut_f = find_frame_in_video(cut_s, videofile_start_end)
    e_cut_idx, e_cut_f = find_frame_in_video(cut_e, videofile_start_end)
    for fname in [s_cut_f, e_cut_f]:
        if frame_cant_find_err in fname:
            return c_dict
    if s_cut_f == e_cut_f:
        c_dict[f"video_files_{cam}"] = [s_cut_f]
        c_dict[f"inVideo_frame_start_end_{cam}"] = [(s_cut_idx, e_cut_idx)]
    else:
        c_dict[f"video_files_{cam}"] = [s_cut_f, e_cut_f]
        vid_start, vid_end = videofile_start_end[s_cut_f]
        s_video_last_frame = vid_end - vid_start + 1
        c_dict[f"inVideo_frame_start_end_{cam}"] = [(s_cut_idx, s_video_last_frame), (1, e_cut_idx)]
    return c_dict

def generate_cross_obj(rungTouch_file, file_base, animal,
                       ecube_loc = False,
                       ecube_sync_channel = False):
    initialized_variables(rungTouch_file, animal)
    start_time = rungTouch_file.replace(ladder_csv_prefix, "").replace(ladder_csv_postfix, "")
    print(ladder_csv_prefix)
    start_datetime = datetime.strptime(start_time, "%Y-%m-%d_%H-%M-%S")
    rungTouch_arr = create_align_matrix(rungTouch_file)
    time_past = round( len(rungTouch_arr['sample_idx']) / rung_sampling_Hz )
    end_datetime = start_datetime + timedelta(seconds=time_past)
    # Future feature: to resolve the start, end of the csv files before the first / after the last sync pulse
    # next_peek_rungTouch_file = find_next_rungTouch_csv(rungTouch_file, end_datetime)
    start_str = start_datetime.strftime('%Y-%m-%d_%H-%M-%S')
    end_str = end_datetime.strftime('%Y-%m-%d_%H-%M-%S')
    l_beam, m_beam, r_beam = [overlap_merging(remove_beam_broken_glitch(find_ranges(rungTouch_arr[x])), grace_value = 1000) for x in ['beam_left', 'beam_middle', 'beam_right']]
    TI_A = get_rungTouch_interval(rungTouch_arr["touch_0x5A"])
    TI_B = get_rungTouch_interval(rungTouch_arr["touch_0x5B"])
    save_obj = {
        "videos_0x5B_status" : False,
        "videos_0x5A_status" : False,
        "left_beam_broken_interval" : l_beam,
        "middle_beam_broken_interval" : m_beam,
        "right_beam_broken_interval" : r_beam,
        "touch_interval_0x5A_raw" : TI_A,
        "touch_interval_0x5B_raw" : TI_B,
        "touch_interval_0x5A" : [overlap_merging(x, grace_value=50) for x in TI_A],
        "touch_interval_0x5B" : [overlap_merging(x, grace_value=50) for x in TI_B],
        "start_date_time": start_datetime,
        "end_date_time": end_datetime,
        "valid_crosses" : [] # a list of cross dictionaries
        }
    for info_tuple in [("touch_0x5A", num_rungs), ("touch_0x5B", num_rungs),
                        ("beam_state", 3), ("light_state", 1), ("sync_signal", 1)]:
        device, num_sensors = info_tuple
        device_activity = get_activate_time(rungTouch_arr, device, num_sensors)
        save_obj[f"{device}_activate_seconds"] = device_activity
    # The mouse should only be able to break 1 beam at a time, if this happens, it usually means that the beam is blocked by something else
    beam_stats = save_obj["beam_state_activate_seconds"]
    if sum(beam_stats) > (time_past + 10):
        save_obj["hardware_issue"] = "beam_blocked_by_something_else"
        print(f"beam blocked by something else, the activation time was: {beam_stats}")
        valid_cross_dicts = simple_get_valid_cross(rungTouch_arr, save_obj)
    elif ecube_loc:
        valid_cross_dicts = simple_get_valid_cross(rungTouch_arr, save_obj)
    else:
        valid_cross_dicts = get_valid_crosses_range(rungTouch_arr, save_obj)

    for cross_dict in valid_cross_dicts:
        cross_dict['rungTouch_obj_start'] = start_str
    
    for camera, side in zip(["camera1", "camera2"], ["videos_0x5B", "videos_0x5A"]):
        timestamps_files_times = find_video_timestamps(f"{root}/{camera}_video_timestamps", start_time)
        if timestamps_files_times:
            sync_missing, align_status, rungTouch_arr = align_to_videos(rungTouch_arr, timestamps_files_times, camera)
            save_obj[f"{side}_sync_missing_idx"] = sync_missing
            save_obj[f"{side}_status"] = align_status
            save_obj[side] = [x[0] for x in timestamps_files_times] # save only the filename
            if align_status == "good":
                frame_range = get_frame_file_range(save_obj[side])
                save_obj[f"{side}_expected_frames"], save_obj[f"{side}_record_frames"] = get_frame_completion(save_obj[side], fps)
                for cross_dict in valid_cross_dicts: 
                    cross_dict = fill_video_attribute(camera, frame_range, cross_dict, rungTouch_arr)
            else:
                print(f"video alignment not good, don't cut for {camera}")
    save_obj["valid_crosses"] = valid_cross_dicts
    obj_path=f"{root}/rungTouch_objs"
    os.makedirs(obj_path, exist_ok=True)
    obj_fname = f"{obj_path}/rungTouch_{animal}_{start_str}_To_{end_str}.pkl"
    
    if ecube_loc:
        # aligning ecube data
        e_err_msg = "Ecube alignment is not good, I skip..."
        ecube_files = find_ecube_files(start_datetime, ecube_loc)
        if len(ecube_files) < 6 or len(ecube_files) > 8:
            print(f"I got {len(ecube_files)} ecube files. Expecting 6 to 8, skipping.")
        else:
            sync_missing, ecube_align_status, rungTouch_arr = align_to_ecube(rungTouch_arr, ecube_files, ecube_sync_channel)
            save_obj["ecube_sync_missing_idx"] = sync_missing
            save_obj["ecube_status"] = ecube_align_status
            if ecube_align_status == "good":
                save_obj["ecube_files"] = ecube_files
                for cd in valid_cross_dicts:
                    cs = cd["cross_start"]
                    ce = cd["cross_end"]
                    cd["start_ecube_file_idx"] = rungTouch_arr["ecube_file_idx"][cs]
                    cd["start_ecube_sample_idx"] = rungTouch_arr["ecube_local_sample_idx"][cs]
                    cd["end_ecube_file_idx"] = rungTouch_arr["ecube_file_idx"][ce]
                    cd["end_ecube_sample_idx"] = rungTouch_arr["ecube_local_sample_idx"][ce]    
            else:
                print(f"ecube alignment not good: {ecube_align_status}, skipping ecube")
    
    with open(obj_fname, 'wb') as f:
        pickle.dump(save_obj, f)
    print(f"{obj_fname} has {len(save_obj['valid_crosses'])} crosses. Successfully written!")
    return obj_fname, save_obj

# animal = "RCC00020"
# file_base = "/media/bs001r/watchtower_tmp"
# rungTouch_file= f"{file_base}/{animal}/touch_digital/{animal}-ladder_startAt_2024-09-11_20-27-04_digital.csv"

# animal = "RCCtest"
# file_base = "/media/bs005r"
# rungTouch_file = f'{file_base}/{animal}/touch_digital/{animal}-ladder_startAt_2025-04-26_22-32-23_digital.csv'
# tmp_fname, tmp_obj = generate_cross_obj(rungTouch_file, file_base, animal)
