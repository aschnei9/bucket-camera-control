def match_frames(touch_data, sync_mat):
    for i in range(len(sync_mat) - 1):
        sample_range = np.arange(sync_mat[i][0], sync_mat[i+1][0] + 1)
        frame_range_cam1 = np.linspace(sync_mat[i][1], sync_mat[i+1][1], len(sample_range))
        frame_range_cam2 = np.linspace(sync_mat[i][2], sync_mat[i+1][2], len(sample_range))
        touch_data['frame_camera1'][sample_range] = frame_range_cam1
        touch_data['frame_camera2'][sample_range] = frame_range_cam2
    return touch_data

def get_state_machine(rungTouch_arr, num_samples):
    minimum_blick_interval = 5000 # 5s, prevents fast switching between idle and short state after mice breaks the beam and before it touches any rungs
    touched = ((rungTouch_arr['touch_0x5A'] > 0) & (rungTouch_arr['touch_0x5A'] < 2000)) | ((rungTouch_arr['touch_0x5B'] > 0) & (rungTouch_arr['touch_0x5B'] < 2000))
    state_arr = []
    cur_state = 0 # default to idle
    last_state_change_idx = 0
    # I used binary to represent beam state
    b_arr = rungTouch_arr['beam_state']
    for i in range(num_samples):
        beam_binary = f'{b_arr[i]:03b}'
        if cur_state == 0: # 0 -> idle
            if beam_binary[0] == '1' or beam_binary[2] == '1': # left or right beam broken
                cur_state = 1 # switch to short
                last_state_change_idx = i
        elif cur_state == 1: # 1 -> short
            if ((last_state_change_idx - i) > minimum_blick_interval) and touched[i] == 0:
                cur_state = 0 # switch back to idle
                last_state_change_idx = i
            if beam_binary[1] == '1':
                cur_state = 2 # switch to long
                last_state_change_idx = i
        elif cur_state == 2:
            if ((last_state_change_idx - i) > minimum_blick_interval) and touched[i] == 0:
                cur_state = 0 # switch back to idle
                last_state_change_idx = i
        state_arr.append(cur_state)
    state_arr = np.array(state_arr).astype("int")
    return state_arr

def get_timestamp_df(ts_file):
    df = np.array(read_csv(ts_file)[1:])
    filename_col = np.full((df.shape[0], 1), ts_file)
    df = np.hstack((df, filename_col))
    return df

def get_sync_start_duration(df, sample_freq, sync_col=1, timestamp_col = 0, offset = 0):
    sync_signal = [int(row[sync_col]) for row in df]
    sync_frames = find_ranges(sync_signal, offset = offset)
    sync_info = []
    for sync_range in sync_frames:
        start, end = sync_range
        try:
            start_time = float(df[start][timestamp_col]) # something like this: 1726245905.370929
            end_time = float(df[end][timestamp_col])
        except ValueError:
            raise ValueError("Function get_sync_start_duration() received a non-numeric value for timestamps")
        signal_length = round( (end_time - start_time) * 2 )/2 # sync signal length (in seconds)
        sync_info.append([start, signal_length, start_time])
    return sync_info

def get_time_stamp(request):
    global last_frame_ts, dropped_frame_threshold
    current_frame_ts = time.time()
    if last_frame_ts is not None:
        time_diff = current_frame_ts - last_frame_ts
        if time_diff > dropped_frame_threshold:
            print(f"Dropped frame detected! Time since last frame: {time_diff:.4f} seconds")
            write_log(log_file, f"Dropped frame at frame {frame_count + 1}, time difference: {time_diff:.4f}\n")
    last_frame_ts = current_frame_ts

def get_cross_frames(cut_dict, camera):
    frame_start = cut_dict[f"{camera}_frame_start"]
    frame_end = cut_dict[f"{camera}_frame_end"]
    cut_start = max(frame_start - buf, 1)
    cut_end = frame_end + buf # it's ok to go over the video limit, will deal with that later
    return (cut_start, cut_end)

def count_lines(filename):
    if filename not in vid_frameNum_dict:
        with open(filename) as f:
            vid_frameNum_dict[filename] = len(f.readlines())
    return vid_frameNum_dict[filename]


        # if onLadder_during_pre_beam:
        #     cd["cross_start"] = onLadder_during_pre_beam[-1][0] if enter_right != exit_right else onLadder_during_pre_beam[0][0] # things are different in a u-turn situation
        # else:
        #     cd["cross_start"] = side_beam_pre[0]
        # if onLadder_during_post_beam:
        #     cd["cross_end"] = onLadder_during_post_beam[0][1] if enter_right != exit_right else onLadder_during_post_beam[-1][1]
        # else:
        #     cd["cross_end"] = side_beam_post[0]
        # if len(onLadder_during_pre_beam) == 0:
        #     cd["direction"] = f"error1_NoPreEdgeTouch_{direction}"
        #     cd["cross_start"] = side_beam_pre[0]
