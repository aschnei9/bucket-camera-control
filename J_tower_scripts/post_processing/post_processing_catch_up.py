from legacy.post_processing_utils import *
from legacy.post_gen_cross_objs import generate_cross_obj
from legacy.post_extract_cross_clips import cut_video_from_rungTouch_obj
import pickle
import sys
cage = sys.argv[1] # cage1, cage2, or cage3
digi_files = glob.glob(f"/media/bs001r/watchtower_tmp/{cage}/touch_digital/*.csv")
digi_files.sort()
for f in digi_files[::-1]:
    print(f, cage)
    obj_fname, cross_obj = generate_cross_obj(f, cage)
    cut_video_from_rungTouch_obj(obj_fname, cage)