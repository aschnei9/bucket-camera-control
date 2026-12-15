# bucket_video.py review after the first real recording (FR, 2026-12-15)

Reviewed commit `eff392e` against its first full recording, then aligned that recording's video to
the EEG. Written 2026-12-15 by a Claude session in the face_demo analysis repo. This is feedback
only: no code in this repo was changed. The plan it implements is `BUCKET_SYNC_PLAN.md`.

**Data used:**
- EEG: kermit `Aidan/eegtest/2026-12-15_09-03-36`, 09:06-14:35, no recording gaps. The sync code
  arrives on analog channel CSC38.
- Video: kermit `Aidan/bucket_videos/FR`, two runs.
  - Run 1: 09:06-13:23, 52 files. It ended when the watchdog restarted the camera.
  - Run 2: 13:24-14:35, 14 files.

**Bottom line:** the method works. Every frame gets an EEG time. Video motion vs EEG muscle activity
stays at a flat ~+0.1 s lag over all 5.4 h, where the old frame-count method drifts +1 s/h. The
problems below are about getting every file and log off the Pi reliably, and about the Neuralynx
TTL input.

## Works as intended (verified on the FR data)
- Per-frame `sensor_boottime_us` (= encoder.firsttimestamp + timestamp): absolute CLOCK_BOOTTIME,
  contiguous `frame_global`, 0 dropped frames in 587,773 frames (max interval 34.7 ms).
- Random-duration sync code on GPIO21: present on CSC38 for the entire EEG (1,967 pulses, strictly
  alternating); run-2 Pi edge log matches CSC38 unambiguously (duration match 0.01 ms vs 486 ms for
  the next-best offset); linear map residual SD 0.33 ms (rising edges).
- File split without camera restart; Eastern-time filenames; watchdog restart worked (run 1 -> run 2).

## Problems found
1. **events.log / sync_edges.csv are uploaded ONLY on a clean Ctrl+C exit.** The watchdog's
   `os._exit(1)` (run 1, ~13:24:36) skipped them, so run 1's edge log is still on the Pi. Run 1 could
   only be aligned by extrapolating run 2's map. Fix: upload a copy of the edges/events files at every
   chunk rotation (remove=False), and add a startup sweep that uploads orphaned files from earlier runs.
2. **The in-progress chunk is lost on a hard exit** (run 1: ~13:23:31 -> hang, still on the Pi), and
   its CSV rows are in an unflushed Python buffer, so even the local copy may be short. Fix: flush the
   frame CSV every N frames (or line-buffer it); the startup sweep uploads leftovers.
3. **Final chunk upload truncated:** `FR_bucket_2026-12-15_14-30-18.h264` on kermit is exactly
   15,728,640 bytes (15 MiB) for 8,053 frames (~60 MB expected). Likely `join(timeout=90)` expired and
   the process exited mid-copy (the daemon thread died). Also, the helper writes straight to the final
   remote name, so a partial file looks complete. Fix: upload to `<name>.part` and rename on success;
   longer/no timeout at shutdown; verify remote size == local size before deleting the local file.
   Confirmed: ffmpeg decodes only 1,681 of its 8,053 logged frames. The full file should still be on
   the Pi (the local copy is removed only on success).
4. **Watchdog exit leaves the sync pin in its current state** (run 1 died with the pin HIGH). The next
   run's `GPIO.setup(LOW)` + first HIGH then land within ~1 ms, which merges into one EEG edge. Harmless
   for matching (drop the first pulse) but worth noting; an `atexit`-independent fix is to set the pin
   LOW in the watchdog before `os._exit`.
5. **Events.nev got no TTL events** (only Start/Stop Recording) although Cheetah has all 4 ports set
   as inputs with events enabled. The code currently reaches the EEG only via the analog CSC38 BNC.
   Plan layer 1 (TTL input) is not working yet: check which port/bit the line is on, and whether 3.3 V
   reads as high.
6. Minor: `auto_utils.timezone` is still America/Chicago (only used by other scripts now); the upload
   failure path logs but nothing retries during the run.

## Not a problem
- CLOCK_BOOTTIME rate wanders slowly (map residual curve within +/-0.7 ms over 70 min, probably NTP
  steering). Irrelevant at 33 ms/frame; a piecewise map between edges removes it.

## Alignment result (independent check)
Frame-difference motion (all 66 files) vs CSC43 300-600 Hz pEMG, 50 ms bins, 10-min windows:
- new map: best lag +0.05..+0.15 s in all 31 windows over 5.4 h (run 1 extrapolated AND run 2), flat,
  r 0.5-0.7. Constant ~+0.1 s = motion after muscle activity (physiological), no drift, no jump.
- old style (first frame + f/30): lag grows ~1 s/h (run 1 hits the +3 s search limit; true +4.4 s).
Analysis outputs (not in this repo): `/gpfs/radev/scratch/levenstein/as4955/fr_sync_2026-12-15/` on the
Yale HPC: `lag_windows.csv/.png`, `map_qc.png`, and `FR_frames_eeg_time.csv.gz` (every frame -> EEG s).

## To do on the Pi now
- Upload run 1's `FR_2026-12-15_09-06-5*_sync_edges.csv` and `_events.log`, plus its unfinished last
  video file and CSV (from ~13:23:31). With run 1's edge log, run 1 gets a direct fit instead of an
  extrapolated one.
- Re-upload the complete `FR_bucket_2026-12-15_14-30-18.h264`; the copy on kermit is cut off at 15 MiB.
