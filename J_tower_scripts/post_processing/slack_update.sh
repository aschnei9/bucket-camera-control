#!/bin/bash

export OMP_NUM_THREADS=1
echo $OMP_NUM_THREADS
export OPENBLAS_NUM_THREADS=1
export NUM_WORKERS=1
export MKL_NUM_THREADS=1
export NUMEXPR_NUM_THREADS=1
cd /hlabhome/jimmy.zhong/als_ladder/J_tower_scripts/post_processing

python3 slack_update.py


