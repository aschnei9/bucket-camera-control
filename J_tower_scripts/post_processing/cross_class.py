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
import pandas as pd
import sys

ts_postfix = "_sync_timestamp.csv"
ladder_csv_postfix = "_digital.csv"
frame_cant_find_err = "frame not in"

def overlap_merging(list_of_tuples, grace_value = 0):
    sorted_list = sorted(list_of_tuples, key=lambda x: x[0])
    merged_list = []
    for start, end in sorted_list:
        if not merged_list or start > merged_list[-1][1] + grace_value:
            merged_list.append((start, end))
        else:
            merged_list[-1] = (merged_list[-1][0], max(merged_list[-1][1], end))
    return merged_list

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

class Cross:
    def __init__(self, animal,
        cross_start, cross_end, digital_file, digital_file_start_datatime,
        rungTouch_obj_file, direction, err_msg, raw_TI_0x5A, raw_TI_0x5B, # TI for touch interval
        middle_beam_broken = None,
        left_beam_broken_before = None, right_beam_broken_before = None,
        left_beam_broken_after = None, right_beam_broken_after = None,
        rung_sampling_Hz = 1000, TI_overlap_merging_grace = 50, video_buf = 2, fps = 60
        ):
        self.animal = animal
        self.cross_start = cross_start
        self.cross_end = cross_end
        self.direction = direction
        self.err_msg = err_msg
        self.rung_sampling_Hz = rung_sampling_Hz
        self.TI_overlap_merging_grace = TI_overlap_merging_grace
        self.digital_file_start_datatime = digital_file_start_datatime
        cross_st = digital_file_start_datatime + timedelta(seconds = cross_start/1000)
        self.start_time = cross_st
        self.obj_start_str = digital_file_start_datatime.strftime('%Y-%m-%d_%H:%M:%S')
        self.str_start_time = cross_st.strftime("%Y-%m-%d\n%H:%M:%S.%f")[:-3]
        cur_root = rungTouch_obj_file.split(animal)[0] + animal
        self.files = {
            "cur_root":cur_root,
            "digital_touch_file":os.path.basename(digital_file),
            "rungTouch_obj_file":os.path.basename(rungTouch_obj_file),
            "cross_img": f"analysis/{self.obj_start_str}/{animal}_startAt{self.obj_start_str}_sample{cross_start}-{cross_end}_touchGraph.png"
        }
        self.video_attr = {}
        self.touch_interval = { "0x5A_raw":raw_TI_0x5A, "0x5B_raw":raw_TI_0x5B }
        self.process_touch()
        self.beam_record = {
            "left_beam_broken_before" : left_beam_broken_before, 
            "right_beam_broken_before" : right_beam_broken_before,
            "middle_beam_broken" : middle_beam_broken,
            "left_beam_broken_after" : left_beam_broken_after,
            "right_beam_broken_after" : right_beam_broken_after
        }
        self.stats = { "cross_duration" : (cross_start - cross_end)/rung_sampling_Hz }

    def __str__(self):
        '''
        Description of a cross
        '''
        files = self.files
        rt = files['cur_root']
        obj_f = f"{rt}/touch_digital/{files['rungTouch_obj_file']}"
        cross_img = f"{rt}/analysis/{self.obj_start_str}/{files['cross_img']}"
        msg = f"{self.animal} crossed at {self.str_start_time}, lasted {self.direction} seconds.\n"
        msg += f"start time: {self.cross_start} of {obj_f}"
        msg += f"croos img: {cross_img}"
        for side in ["0x5A", "0x5B"]:
            msg += f"touches on {side}: {self.touch_interval[side]}\n"
            cross_clip = files[f"{side}_clip"]
            if cross_clip:
                msg += f"video: {cross_clip}\n"
        return

    def process_touch(self, threshold = 0.1):
        for side in ["0x5A", "0x5B"]:
            raw_TI = self.touch_interval[f"{side}_raw"]
            # assumes that an animal cannot touch -> lift -> touch again in less than 50 milli seconds
            merged_TI = [overlap_merging(x, grace_value=self.TI_overlap_merging_grace) for x in raw_TI]
            # assuming that any touch < 0.1s is not a foot step, it's probably a whisker / nose / head
            # threshold = 0.1 second
            no_glitch_TI = []
            num_glitch = 0
            for rung in merged_TI:
                no_glitch_touch = []
                for touch in rung:
                    if touch[1] - touch[0] > threshold * self.rung_sampling_Hz:
                        no_glitch_touch.append(touch)
                    else:
                        num_glitch += 1
                no_glitch_TI.append(no_glitch_touch)
            self.touch_interval[side] = merged_TI
            self.touch_interval[f"{side}_no_glitch"] = no_glitch_TI
            self.touch_interval[f"{side}_num_glitch"] = num_glitch

    def fill_video_attribute(self, cam, videofile_start_end, rungTouch_arr):
        assert self.cross_start < self.cross_end, f"Error, cross_end <= cross_start, check:\n{self}"
        buf = self.video_buf * self.fps
        ra_in_range = rungTouch_arr[self.cross_start:self.cross_end]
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
        self.video_attr[f"frame_start_end_{cam}"] = (global_fs, global_fe)
        self.video_attr[f"cut_start_end_{cam}"] = (cut_s, cut_e)
        self.video_attr[f'frame_sample_dict_{cam}'] = frame_sample_dict
        s_cut_idx, s_cut_f = find_frame_in_video(cut_s, videofile_start_end)
        e_cut_idx, e_cut_f = find_frame_in_video(cut_e, videofile_start_end)
        for fname in [s_cut_f, e_cut_f]:
            if frame_cant_find_err in fname:
                return
        if s_cut_f == e_cut_f:
            self.video_attr[f"video_files_{cam}"] = [s_cut_f]
            self.video_attr[f"inVideo_frame_start_end_{cam}"] = [(s_cut_idx, e_cut_idx)]
        else:
            self.video_attr[f"video_files_{cam}"] = [s_cut_f, e_cut_f]
            vid_start, vid_end = videofile_start_end[s_cut_f]
            s_video_last_frame = vid_end - vid_start + 1
            self.video_attr[f"inVideo_frame_start_end_{cam}"] = [(s_cut_idx, s_video_last_frame), (1, e_cut_idx)]
        self.files[f"clip_{cam}"] = f"cross_clips/{self.obj_start_str}/{cam}/{self.animal}_{cam}_startAt{self.obj_start_str}_sample{self.cross_start}-{self.cross_end}"




