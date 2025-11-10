# IMPORTANT note from Jimmy: this is not really a python script.
# This is a markdown with instruction.

<----------- run below code in shell (linux command line) ---------------->

conda activate rungTouch
export OMP_NUM_THREADS=4
echo $OMP_NUM_THREADS
export OPENBLAS_NUM_THREADS=4
export NUM_WORKERS=1
export MKL_NUM_THREADS=4
export NUMEXPR_NUM_THREADS=4
cd /hlabhome/jimmy.zhong/als_ladder/J_tower_scripts/post_processing


<----------- after typing in the shell commands, run these in python ---->

'''
This code chunk checks whether all touch digital files in a folder has a corresponding rungTouch.pkl
If not, start processing again.
'''
from post_pro_utils import *
from gen_cross_objs import *
from extract_cross_clips import *

import os
NCPU = '1'
os.environ['OPENBLAS_NUM_THREADS'] = NCPU
os.environ['NUM_WORKERS'] = NCPU
os.environ['MKL_NUM_THREADS'] = NCPU
os.environ['NUMEXPR_NUM_THREADS'] = NCPU
os.environ['OMP_NUM_THREADS'] = NCPU

file_base = "/media/bs005r"
for animal in ["RCC00072", "RCC00073", "RCC00074", "RCC00075"]:
    print(animal)
    digi_files = glob.glob(f"{file_base}/{animal}/touch_digital/*.csv")
    # digi_files = glob.glob(f"{file_base}/{animal}/*/touch_digital/*.csv")
    digi_files.sort()
    for f in digi_files:
        file_name = os.path.basename(f)
        timestamp_str = file_name.split("_")[2] + "_" + file_name.split("_")[3]
        obj_fname = f"{file_base}/{animal}/rungTouch_objs/rungTouch_{animal}_{timestamp_str}_*.pkl"
        rungTouch_obj_matches = glob.glob(obj_fname)
        # print(f"predicted obj name is {obj_fname}")
        if len(rungTouch_obj_matches) == 0:
            print(f"processing {file_name} now, it has not been processed")
            obj_fname, cross_obj = generate_cross_obj(f, file_base, animal)
            print("cross time are:", [x['cross_duration'] for x in cross_obj['valid_crosses']])
            cut_video_from_rungTouch_obj(obj_fname, file_base, animal)
        elif len(rungTouch_obj_matches) == 1:
            print(f"I already got {rungTouch_obj_matches[0]}, not doing anything")
        else:
            print(f"Unexpected ERROR. Here are the matches: {rungTouch_obj_matches}")



<---------- The shell commands below moves files into an analysis location: /media/HlabShare/jimmy_work/als_ladder_data  -------------> 

animal=RCC00051
time=2025-06-19_to_2025-06-24
old_base="/media/bs005r/ALS/${animal}/${animal}_${time}"
new_base="/media/HlabShare/jimmy_work/als_ladder_data/${animal}"
cp ${old_base}/rungTouch_objs/* ${new_base}/rungTouch_objs/. &
cp ${old_base}/touch_digital/* ${new_base}/touch_digital/.
cp -r ${old_base}/cross_clips/* ${new_base}/cross_clips/.



<---------- Below is code for Jimmy, useful, but not for the normal ladder pipeline --------->
'''
This code chunk redo rungTouch objs in a specific time frame
'''
from post_pro_utils import *
from gen_cross_objs import *
from extract_cross_clips import *
import os
NCPU = '1'
os.environ['OPENBLAS_NUM_THREADS'] = NCPU
os.environ['NUM_WORKERS'] = NCPU
os.environ['MKL_NUM_THREADS'] = NCPU
os.environ['NUMEXPR_NUM_THREADS'] = NCPU
os.environ['OMP_NUM_THREADS'] = NCPU

start_time = datetime.strptime("2025-06-22_17-08-01", "%Y-%m-%d_%H-%M-%S")
end_time = datetime.strptime("2025-06-23_08-20-01", "%Y-%m-%d_%H-%M-%S")
file_base = "/media/bs005r"
animal = "RCC00045Ladder"
digi_files = glob.glob(f"{file_base}/{animal}/touch_digital/*.csv")
digi_files.sort()
for f in digi_files:
    file_name = os.path.basename(f)
    timestamp_str = file_name.split("_")[2] + "_" + file_name.split("_")[3]
    file_time = datetime.strptime(timestamp_str, "%Y-%m-%d_%H-%M-%S")
    if start_time <= file_time <= end_time:
        print(file_name, animal)
        obj_fname, cross_obj = generate_cross_obj(f, file_base, animal, "/media/bs006r/RCC45_46_47_record/RCC00045_L4_W2_2025-06-22_17-08-01", 2)
        print("cross time are:", [x['cross_duration'] for x in cross_obj['valid_crosses']])

'''
Process an individual touch digital file
'''
animal = "RCC00033"
file_base = "/media/bs005r"
for f_name in ["RCC00033-ladder_startAt_2025-01-30_12-24-59_digital.csv",
 "RCC00033-ladder_startAt_2025-01-30_13-25-01_digital.csv"]:
    f=f"{file_base}/{animal}/touch_digital/{f_name}" # {animal}_2025-01-15_to_2025-01-20/
    obj_fname, cross_obj = generate_cross_obj(f, file_base, animal)
    cut_video_from_rungTouch_obj(obj_fname, file_base, animal)

find cross_clips -type f -name "*.mp4" | wc -l

jupyter notebook --port=8005 --no-browser --allow-root
