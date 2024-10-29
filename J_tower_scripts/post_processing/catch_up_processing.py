# conda activate /hlabhome/chopra.r/.conda/envs/chopravi/
# export OMP_NUM_THREADS=4
# echo $OMP_NUM_THREADS
# export OPENBLAS_NUM_THREADS=4
# export NUM_WORKERS=1
# export MKL_NUM_THREADS=4
# export NUMEXPR_NUM_THREADS=4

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

start_time = datetime.strptime("2024-10-29_12-59-00", "%Y-%m-%d_%H-%M-%S")
end_time = datetime.strptime("2024-10-30_12-00-00", "%Y-%m-%d_%H-%M-%S")

file_base = "/media/bs005r" # "/media/bs006r"
for animal in ["RCC00028"]: # ["JMN00001", "JMN00002", "RCC00023", "RCC00024"]:
    print(animal)
    digi_files = glob.glob(f"{file_base}/{animal}/touch_digital/*.csv")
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

# file_base = "/media/bs005r/ALS"
# animal = "RCC00023"
# f="/media/bs005r/ALS/RCC00023/touch_digital/RCC00023-ladder_startAt_2024-10-11_01-31-58_digital.csv"
# file_name = os.path.basename(f)
# timestamp_str = file_name.split("_")[2] + "_" + file_name.split("_")[3]
# obj_fname, cross_obj = generate_cross_obj(f, file_base, animal)
# cut_video_from_rungTouch_obj(obj_fname, file_base, animal)

