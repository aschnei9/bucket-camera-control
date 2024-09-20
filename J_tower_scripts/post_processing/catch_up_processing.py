# conda activate hlab
# export OMP_NUM_THREADS=4
# echo $OMP_NUM_THREADS
# export OPENBLAS_NUM_THREADS=4
# export NUM_WORKERS=1
# export MKL_NUM_THREADS=4
# export NUMEXPR_NUM_THREADS=4

from post_pro_utils import *
from gen_cross_objs import *
from extract_cross_clips import *

file_base = "/media/bs006r"
cage = "RCC00022" # cage1, cage2, or cage3
digi_files = glob.glob(f"{file_base}/{cage}/touch_digital/*.csv")
digi_files.sort()
for f in digi_files:
    print(f, cage)
    obj_fname, cross_obj = generate_cross_obj(f, file_base, cage)
    print("cross time are:", [x['cross_duration'] for x in cross_obj['valid_crosses']])
    cut_video_from_rungTouch_obj(obj_fname, cage)

