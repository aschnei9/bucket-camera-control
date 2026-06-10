#!/bin/bash

conda activate rungTouch
export OMP_NUM_THREADS=4
echo $OMP_NUM_THREADS
export OPENBLAS_NUM_THREADS=4
export NUM_WORKERS=1
export MKL_NUM_THREADS=4
export NUMEXPR_NUM_THREADS=4
cd /hlabhome/jimmy.zhong/als_ladder/J_tower_scripts/post_processing

python3 slack_update.py


