# conda activate /hlabhome/chopra.r/.conda/envs/chopravi/
from post_pro_utils import *
from gen_cross_objs import generate_cross_obj
from extract_cross_clips import cut_video_from_rungTouch_obj

## cage1:
# /media/bs001r/watchtower_tmp/cage1/cross_clips/rungTouch_cage1_2024-09-08_17-32-31_To_2024-09-08_18-02-31.pkl

## cage2:
# /media/bs001r/watchtower_tmp/cage2/touch_digital/cage2-ladder_startAt_2024-09-08_17-34-22_digital.csv

file_base = "/media/bs001r/watchtower_tmp"
cage = "cage3" # cage1, cage2, or cage3
digi_files = glob.glob(f"{file_base}/{cage}/touch_digital/*.csv")
digi_files.sort()
for f in digi_files:
    print(f, cage)
    obj_fname, cross_obj = generate_cross_obj(f, file_base, cage)
    print("cross time are:", [x['cross_duration'] for x in cross_obj['valid_crosses']])
    cut_video_from_rungTouch_obj(obj_fname, cage)

# /media/bs001r/watchtower_tmp/cage3/cross_clips/2024-08-22_19-48-53/camera2

obj_fname, cross_obj = generate_cross_obj("/media/bs001r/watchtower_tmp/cage3/touch_digital/cage3-ladder_startAt_2024-08-22_19-48-53_digital.csv", "/media/bs001r/watchtower_tmp", "cage3")

cross_obj["valid_crosses"]

# problematic!!! -> beam break was blocked all the time...
# /media/bs001r/watchtower_tmp/cage3/cross_clips/rungTouch_cage3_2024-08-22_19-48-53_To_2024-08-22_20-18-53.pkl

