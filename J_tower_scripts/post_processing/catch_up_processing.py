conda activate rungTouch
export OMP_NUM_THREADS=4
echo $OMP_NUM_THREADS
export OPENBLAS_NUM_THREADS=4
export NUM_WORKERS=1
export MKL_NUM_THREADS=4
export NUMEXPR_NUM_THREADS=4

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
# rungTouch_objs/rungTouch_RCC00028_2024-12-02_04-37-40_To_2024-12-02_05-07-40.pkl
# rungTouch_objs/rungTouch_RCC00028_2024-12-02_22-08-24_To_2024-12-02_22-38-24.pkl
start_time = datetime.strptime("2024-12-02_05-08-41", "%Y-%m-%d_%H-%M-%S")
end_time = datetime.strptime("2024-12-02_22-07-45", "%Y-%m-%d_%H-%M-%S")

file_base = "/media/bs005r/ALS" # "/media/bs006r"
for animal in ["RCC00028"]: # ["RCC00027", "RCC00023", "RCC00024"]:
    print(animal)
    digi_files = glob.glob(f"{file_base}/{animal}/*/touch_digital/*.csv")
    digi_files.sort()
    for f in digi_files:
        file_name = os.path.basename(f)
        # RCC00023-ladder_startAt_2024-10-06_15-36-54_digital.csv
        timestamp_str = file_name.split("_")[2] + "_" + file_name.split("_")[3]
        file_time = datetime.strptime(timestamp_str, "%Y-%m-%d_%H-%M-%S")
        if start_time <= file_time <= end_time:
            print(file_name, animal)
            obj_fname, cross_obj = generate_cross_obj(f, file_base, animal)
            print("cross time are:", [x['cross_duration'] for x in cross_obj['valid_crosses']])
            cut_video_from_rungTouch_obj(obj_fname, file_base, animal)

# bad rung touch file:
# =>  RCC00028-ladder_startAt_2024-12-02_05-07-41_digital.csv

for f_name in ["RCC00024-ladder_startAt_2024-12-03_12-26-22_digital.csv"]:
    file_base = "/media/bs005r/ALS"
    animal = "RCC00024"
    f=f"{file_base}/{animal}/RCC00024_2024-11-23_to_2024-12-03/touch_digital/{f_name}"
    obj_fname, cross_obj = generate_cross_obj(f, file_base, animal)
    cut_video_from_rungTouch_obj(obj_fname, file_base, animal)


# "RCC00024-ladder_startAt_2024-10-17_20-49-17_digital.csv","RCC00024-ladder_startAt_2024-10-18_06-49-39_digital.csv",
# "RCC00024-ladder_startAt_2024-10-18_19-50-10_digital.csv",

