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

start_time = datetime.strptime("2025-01-30_12-23-58", "%Y-%m-%d_%H-%M-%S")# ("2025-02-06_19-20-28", "%Y-%m-%d_%H-%M-%S")
end_time = datetime.strptime("2025-01-30_13-57-01", "%Y-%m-%d_%H-%M-%S")

# file_base = "/media/bs005r"
file_base = "/media/bs005r"
for animal in ["RCC00033", "RCC00034"]: # "RCC00027", "RCC00028", "RCC00031", "RCC00032"
    print(animal)
    digi_files = glob.glob(f"{file_base}/{animal}/touch_digital/*.csv")
    # digi_files = glob.glob(f"{file_base}/{animal}/*/touch_digital/*.csv")
    digi_files.sort()
    for f in digi_files:
        file_name = os.path.basename(f)
        timestamp_str = file_name.split("_")[2] + "_" + file_name.split("_")[3]
        file_time = datetime.strptime(timestamp_str, "%Y-%m-%d_%H-%M-%S")
        if start_time <= file_time <= end_time:
            print(file_name, animal)
            obj_fname, cross_obj = generate_cross_obj(f, file_base, animal)
            print("cross time are:", [x['cross_duration'] for x in cross_obj['valid_crosses']])
            cut_video_from_rungTouch_obj(obj_fname, file_base, animal)

# rung touch file that's not run due to a previous bug:
# => RCC00028-ladder_startAt_2024-12-02_05-07-41_digital.csv
# => RCC00024-ladder_startAt_2024-12-15_19-52-52_digital.csv

# rungTouch_objs/rungTouch_RCC00033_2025-01-30_11-54-58_To_2025-01-30_12-24-58.pkl
# rungTouch_objs/rungTouch_RCC00033_2025-01-30_13-25-01_To_2025-01-30_13-55-01.pkl
# rungTouch_objs/rungTouch_RCC00033_2025-01-30_13-55-02_To_2025-01-30_14-25-02.pkl
# rungTouch_objs/rungTouch_RCC00033_2025-01-30_14-25-03_To_2025-01-30_14-55-03.pkl

# RCC00027-ladder_startAt_2024-12-25_20-33-29_digital.csv => long crosses due to faulty sensor

animal = "RCC00033"
file_base = "/media/bs005r"
for f_name in ["RCC00033-ladder_startAt_2025-01-30_12-24-59_digital.csv",
 "RCC00033-ladder_startAt_2025-01-30_13-25-01_digital.csv"]:
    f=f"{file_base}/{animal}/touch_digital/{f_name}" # {animal}_2025-01-15_to_2025-01-20/
    obj_fname, cross_obj = generate_cross_obj(f, file_base, animal)
    cut_video_from_rungTouch_obj(obj_fname, file_base, animal)

## for copying the files to a backup location
animal=RCC00027
time=2025-01-25_to_2025-01-30
old_base="/media/bs005r/ALS/${animal}/${animal}_${time}"
new_base="/media/HlabShare/jimmy_work/als_ladder_data/${animal}"
cp ${old_base}/rungTouch_objs/* ${new_base}/rungTouch_objs/. &
cp ${old_base}/touch_digital/* ${new_base}/touch_digital/.
cp -r ${old_base}/cross_clips/* ${new_base}/cross_clips/.


animal=RCC00034
old_base="/media/bs005r/${animal}" # 
new_base="/media/HlabShare/jimmy_work/als_ladder_data/${animal}"
mkdir ${new_base}
cp -r ${old_base}/rungTouch_objs ${new_base}/. &
cp -r ${old_base}/touch_digital ${new_base}/.
cp -r ${old_base}/cross_clips ${new_base}/.

find cross_clips -type f -name "*.mp4" | wc -l

jupyter notebook --port=8005 --no-browser --allow-root
