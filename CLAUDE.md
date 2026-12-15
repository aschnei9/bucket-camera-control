# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this repo is

Hardware + software for a mouse behavioral assay ("the ladder") used in ALS research, plus the video/neural post-processing and analysis pipeline that runs on the recorded data. It spans three layers:

1. **Arduino firmware** (repo root, `.ino` files + `arduino/`, `arduino_lights/`) — drives the physical ladder rig: capacitive-touch rung sensors, IR beam breaks, and lights.
2. **Raspberry Pi scripts** (`J_tower_scripts/`) — one Pi runs the ladder sensors + uploads touch data; separate Pis run cameras that record video synced to those touch events. Includes an automated post-processing pipeline that turns raw recordings into per-crossing video clips.
3. **Offline analysis** (`cross_analysis/`) — Python research code that consumes the processed "cross" data plus ecube neural recordings and sleep-scoring data for behavioral/neural analysis.

There is no build system, dependency manifest (no `requirements.txt`/`environment.yml`/`pyproject.toml`), or test suite anywhere in this repo. Python scripts assume a pre-existing conda environment on the lab's shared filesystem (referenced only in ad hoc comments like `# conda activate hlab`); dependencies must be inferred from each script's imports. Treat this as several coupled but independently-run systems, not one deployable application.

## Running / developing each layer

**Arduino sketches**: open the relevant `.ino` in the Arduino IDE (or `arduino-cli`); the `Adafruit_MPR121` (capacitive touch) and `Adafruit_BusIO` libraries are vendored under `libraries/` and `arduino/libraries/`. There's no shared board config file — check the pin `#define`s at the top of each sketch for the target board.

**Raspberry Pi scripts** (`J_tower_scripts/`): run directly with `python3` on the target Pi (not locally) — they depend on hardware-bound packages (`RPi.GPIO`/`rpi-lgpio`, `picamera2`, `smbus2`) that only work on-device. `setup_raspberry_pi.txt` documents one-time Pi setup (install `rpi-lgpio`, disable wifi/bluetooth, SSH key setup, I2C clock rate for the MPR121 boards). To deploy a change: `scp` the updated file to `~/Desktop/J_tower_scripts` on the target Pi (hostnames look like `<cage>-ladder` or `<cage>-camera1`), matching the pattern already in `setup_raspberry_pi.txt`.

- Camera recording is driven by `camera_recording.sh`, which launches `frame_trigger_continuous_video.py` (or `frame_trigger_bnc_sync.py`) in a `tmux` session named `recording` and loops to `scp` finished CSV/`.h264` files to `marvin.wustl.edu`, restarting the tmux session if it stalls.
- `minimal_camera_recording.sh` / `minimal_video.py` is a stripped-down variant (no sync pin, no animal-name argument) for basic/manual recording.
- The automatic post-processing driver is `J_tower_scripts/post_processing/slack_update.py`, meant to run continuously (via `slack_update.sh`) and process new `touch_digital` CSVs every ~20 minutes.
- `catch_up_processing.py` / `catch_up_processing_instruction.txt` are **not real scripts** — they're runbook snippets meant to be copy-pasted into a shell/REPL to backfill processing the automatic pipeline missed. Don't try to run them as-is.

**cross_analysis**: interactive research code, mostly Jupyter notebooks. No entry point — open the relevant notebook in the environment referenced in its top comment.

## Architecture

### Arduino firmware (rung/beam state machine)

All of `ladder_main.ino`, `ladder_main_free.ino`, `ladder_main_analogue.ino`, `arduino/ladder_main_3BNCoutput/`, and `arduino/beam_fsm/beam_fsm.ino` are **variants of the same core logic**, not independent programs — pick the one matching the physical rig being worked on rather than assuming they should be kept in sync:

- Two `Adafruit_MPR121` capacitive touch boards (I2C addresses `0x5A`/`0x5B`) read 10 rungs each (front/back of the ladder).
- Three IR beam-break sensors (`beam1`/`beam2`/`beam3` = left/center/right) detect a mouse entering/crossing.
- A `State::{IDLE, SHORT, LONG}` state machine drives the light output: `IDLE` (default) → `SHORT` when an end beam breaks → `LONG` when the center beam also breaks (i.e., the mouse has fully entered) → back to `IDLE` after a timeout, gated by a rolling touch-activity average (`ladderOn`) so lights don't flicker off mid-crossing.
- Variants differ in: single vs. dual capacitive-board polling per loop iteration, PWM-proportional touch output vs. binary, and how many/which digital pins carry rung-touch and state-indicator output (used downstream as sync signals for the Pi's `auto_csvWriter_with_pulse.py`).
- `light_control.ino`, `arduino_lights.ino`, `lights/socket_udp_client_lights_ckbn.py` are unrelated to the ladder: they control room lighting over Ethernet UDP (`{"SetCh1":"ON/OFF"}` JSON packets) and are standalone.
- `testing/testing.ino` is a minimal pin-cycling smoke test for the `IDLE`/`SHORT`/`LONG` indicator LEDs, unrelated to sensor logic.

### Raspberry Pi recording pipeline (`J_tower_scripts/`)

Two kinds of Pi run in parallel per cage:
- **Ladder Pi** (`auto_csvWriter_with_pulse.py`): polls both MPR121 boards + beam GPIOs at 1kHz, reads a sync pulse on `sync_pin` (from a Pico generating pseudo-random pulses per `pico_pi_sync_pulses.py` — see below), and writes a `*_digital.csv` (timestamp, sync_pin, beam_state, per-board touch bitmask, light_state) in 30-minute chunks, uploading each via `upload_file`/SSH to the shared drive.
- **Camera Pi(s)**: `frame_trigger_continuous_video.py` runs Picamera2, and on each frame delivery (`pre_callback`) records the frame timestamp plus the current state of `sync_pin` (an **input** here, driven externally by the Pico) into a companion `*_sync_timestamp.csv`, so touch data and video can later be aligned by matching sync-pulse edges (`post_pro_utils.align_to_videos`).
- **Historical note (imx296-specific)**: `camera_recording.sh` sets `trigger_mode` via sysfs only if `/sys/module/imx296/parameters/trigger_mode` exists — this hardware-locks two+ cameras to an external PWM clock for genlock. On single-camera/non-imx296 rigs (e.g. imx477/HQ Camera) this block is a no-op; there is no real "trigger mode" to fall back to on that hardware.
- `frame_trigger_bnc_sync.py` is a **different design**, added for rigs that need per-frame timestamps against an external ephys/DAQ clock rather than Pico-driven multi-camera sync: `sync_pin` is an **output** here, toggled once per captured frame directly from Picamera2's `pre_callback`, and fed out over a BNC patch board. There's no Pico in this setup and the camera cannot be externally triggered (the imx477 sensor has no trigger input) — frames are free-running; the pulse only marks "a frame was just delivered," with a few ms of OS/software latency as the precision floor. It prompts interactively for an animal name (no cage/camera hostname convention assumed) and names chunks `{animal_name}_bucket_{date}`; each finished chunk's video is uploaded to the Yale "Kermit" SMB share (`Aidan/bucket_videos/{animal_name}`) and deleted locally via `auto_utils.upload_file_smb` — the sync CSV stays local only, since the pulses are logged separately on the ephys/DAQ side.
- **Kermit uploads** (`auto_utils.upload_file_smb`): connects to `kermit.med.yale.internal` via the pure-Python `smbprotocol`/`smbclient` package — no `sudo mount.cifs` needed. Credentials are read from `J_tower_scripts/.kermit_credentials` (two lines, `username=`/`password=`), which is gitignored and must be created per-machine (`chmod 600`); it is never committed. Upload runs in a background thread so it doesn't stall the next chunk's recording, and the local file is only deleted after a confirmed successful upload.
- `gen_master_pulse.py` / `ground_truth_pulse_lens.txt` generate the deterministic (seeded) pseudo-random pulse-length sequence that `pico_pi_sync_pulses.py` reproduces on-device — this is what makes independent Pi/Pico sync streams later alignable by matching pulse-length patterns rather than needing a shared clock.
- `J_tower_scripts/legacy/` is a superseded, single-camera-per-Pi ("watchtower") generation of this pipeline (different fps, hardcoded path layout) — reference only, do not build on it.

### Post-processing pipeline (`J_tower_scripts/post_processing/`)

Turns raw per-30-min `*_digital.csv` + `.h264` files into per-crossing clips and Slack status updates:

1. **`post_pro_utils.py`** — shared library: parses `*_digital.csv` into a structured array, finds rung-touch intervals, and aligns rung sync pulses to camera frame timestamps (`align_to_videos`) or to ecube `DigitalPanel` files (`align_to_ecube`) via dynamic-programming pulse-sequence alignment.
2. **`gen_cross_objs.py`** — detects individual crossing events from beam/touch data (direction, timing, optional ecube alignment) and pickles them as `rungTouch_<animal>_<start>_To_<end>.pkl` (a `valid_crosses` list).
3. **`cross_class.py`** — `Cross`, an OOP wrapper around one crossing event: which animal, start/end time, direction (`left_to_right`/`right_to_left`/u-turn variants), per-rung touch intervals for both sensor boards, which beams broke, and (once resolved) which video frames/files correspond to it.
4. **`extract_cross_clips.py`** — cuts the corresponding `.h264` segment(s) into per-crossing `.mp4` clips under `cross_clips/<start>/<camera>/`.
5. **`visualization.py`** — renders a per-cross rung-touch timeline animation and composites it with the camera clip(s) into one video.
6. **`slack_update.py`** — the always-on production driver: every ~20 min, scans each configured cage/animal for new `touch_digital` files, runs steps 2–4 on them, and posts a status summary (frame counts, cross durations, explicit errors if a camera/Pi looks down) to Slack. `slack.py`/`slack_utils.py` are two separate, non-consolidated Slack API wrappers used for this (note: `slack_utils.py` has a hardcoded bot token — treat as a secret needing rotation/removal, not a value to reuse or commit further).
7. **`J_tower_sanity_check.py`** / **`J_tower_random_cross.py`** — watchdog and spot-check utilities that post to Slack independently of the main driver (missing-file alerts, random cross-clip QA samples).
8. **`catch_up_processing*`** — runbook snippets (not scripts) for backfilling processing manually; see above.

### Offline analysis (`cross_analysis/`)

Consumes the `Cross`/`rungTouch_*.pkl` data (plus ecube neural recordings and sleep-scoring output) for behavioral and neural analysis. The only shared infrastructure is a handful of `.py` utility modules; everything else (~40 notebooks, generated PDFs, per-animal data files) is ad hoc single-analysis work — don't try to enumerate or "organize" it as if it were a package.

Shared utilities:
- `animal_performance_query_obj.py` — `AnimalPerformance`: parses query strings like `"reach 5 60th percentile in 20 crosses"` into learning/performance metrics over an animal's cross history.
- `cross_clustering_utils.py` — turns a cross dict into gait/kinematic features (touch timing, center-of-mass, speed) for clustering.
- `cross_gait_utils.py` — classifies crosses into gait categories (`walk`, `trot`, `bound`, u-turn, etc.) built on top of `cross_clustering_utils`.
- `cross_neural_utils.py` — aligns crosses to ecube spike data and matches/tracks sorted neuron clusters across recording blocks.
- `d2_utils.py` — computes the D2 criticality/branching-ratio statistic from cross-aligned spike data.
- `criticality_baseline_files.py` / `neuron_tracks.py` — not code, hand-curated reference data (baseline recording blocks, verified neuron-cluster matches across blocks).
- `extract_ecubeFiles_start_time.py` — indexes ecube file start timestamps to a CSV cache (avoids repeated slow filesystem scans).
- `read_sleep_and_movement_states_utils.py` — parses sleep-scoring (Wake/NREM/REM) and DLC movement-trace output into per-animal timelines.

## Session log

`CHANGE_LOG.md` is an append-only log of what was done in each session in this repo. At the end of a session that made non-trivial changes, add a new dated entry at the bottom (never edit or remove past entries) summarizing what was done and which files were touched.

## Working conventions specific to this repo

- Hostnames encode role: `<cage>-ladder` (sensor Pi) and `<cage>-camera1`/`<cage>-camera2` (camera Pis) — several scripts (`camera_recording.sh`, `auto_csvWriter_with_pulse.py`) parse `$HOSTNAME`/`get_hostname()` to derive cage number and camera identity, and branch on cage name (e.g. `"cage5" in get_hostname()`) for known per-rig pin quirks. Check for these hostname/cage-specific special cases before assuming a script's pin numbers are universal.
- Uploads throughout the Pi scripts go to a hardcoded remote (`jimmy.zhong@marvin.wustl.edu` or similar) via `scp`/`ssh` — there's no config file for this, it's inline in each script.
- Several files carry a hardcoded credential/token (e.g. `slack_utils.py`'s bot token, `slack_update.py`'s webhook URL). Don't propagate these into new files or logs; flag them for removal/rotation rather than treating them as reusable config.
