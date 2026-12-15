# Change Log

Append-only session log for work done in this repo with Claude Code. Each entry is one session: date, a short summary of what was done, and files touched. **Never edit or delete a past entry — only add a new one at the bottom.** If a past entry turns out to be wrong, add a new entry correcting it instead of rewriting history.

Format:
```
## YYYY-MM-DD — one-line title
- what was done, as a few bullets
- files touched: path/to/file, path/to/other
```

---

## 2026-08-10 — Adapt J_tower camera pipeline to imx477, build BNC frame-sync output
- Detected connected camera hardware: Sony IMX477 (Raspberry Pi HQ Camera), not the imx296 the scripts were originally written for.
- Edited `camera_recording.sh` to only set the imx296-specific `trigger_mode` sysfs param when it exists, so the script runs clean on imx477/non-imx296 rigs with no wasted error output.
- Installed `pytz` (needed by `auto_utils.get_str_now()`), ran a test capture, and built a temporary MJPEG live-stream server to help focus/aperture the camera by eye (stream torn down after use, not committed to the repo).
- Determined the rig's real requirement is per-frame timestamps against an external ephys/DAQ clock (not Pico-driven multi-camera genlock, which doesn't apply to a single-camera setup) — an Adafruit KB2040 was considered as a Pico substitute but ruled out for this specific link, since only the Pi's own Picamera2 callback knows real per-frame delivery times.
- Wrote `frame_trigger_bnc_sync.py`: toggles a GPIO output pin (21) once per captured frame instead of reading an external sync input, for output to a BNC patch board feeding the ephys DAQ.
- Verified the toggle logic in software (141 frames, clean alternating pattern, no drops), then hardware-verified with a GPIO21→GPIO26 loopback test (114/114 frames matched real electrical transitions, sub-millisecond fidelity).
- Identified BNC-to-terminal-block adapter pinout from a photo: `⊖` (left terminal) = ground/shield, `⊕` (right terminal) = signal — GPIO21 (pulse) → signal, GND → ground.
- Left off before an end-to-end BNC hookup test.
- files touched: `J_tower_scripts/camera_recording.sh`, `J_tower_scripts/frame_trigger_bnc_sync.py` (new)

## 2026-08-10 — Add CLAUDE.md and this change log
- Wrote `CLAUDE.md`: documents the three-layer architecture (Arduino ladder firmware → Pi recording/post-processing pipeline → offline cross_analysis research code), how to run/deploy each layer, and repo-specific conventions (hostname-encoded roles, hardcoded upload targets, hardcoded credentials to flag rather than reuse).
- Created this file (`CHANGE_LOG.md`) as an append-only record of what gets done in each session, backfilled with the prior session's summary above.
- files touched: `CLAUDE.md` (new), `CHANGE_LOG.md` (new)

## 2026-08-11 — Confirm BNC frame-sync pulses reach the ephys DAQ
- Wired GPIO21 (pulse/signal) to the BNC-to-terminal-block adapter's ⊕ terminal and a Pi GND pin to its ⊖ terminal.
- Ran `frame_trigger_bnc_sync.py` live (via a scratch copy patched to bypass the `cage-camera` hostname-split requirement, since this bench Pi's hostname has no hyphen — same workaround used for the earlier loopback test) so the user could check the output on their DAQ.
- User confirmed the per-frame pulses are clearly visible on the DAQ over the physical BNC connection — end-to-end camera-to-ephys sync hookup is now verified working.
- Stopped the process cleanly (SIGINT); confirmed no leftover camera/GPIO processes.
- files touched: none (test run only, from a scratch copy outside the repo)

## 2026-08-11 — Auto-upload recorded video chunks to the Kermit SMB share
- Goal: automatically copy each finished 5-minute video chunk to the Higley Lab's Kermit share and delete the local copy, instead of the repo's existing scp-to-marvin.wustl.edu pattern.
- `sudo mount -t cifs ...` wasn't usable from this session (no TTY for the sudo password, no passwordless sudo configured). Used a userspace alternative instead: the pure-Python `smbprotocol`/`smbclient` package (`pip3 install --user`, no root needed) to talk to the share directly, no mount required. Verified access by listing the share root and confirming a small test file could be uploaded to and read back from `Aidan/bucket_videos/test_animal/`, then cleaned the test file up.
- Added `auto_utils.upload_file_smb` (+ `_kermit_credentials`/`_ensure_kermit_session` helpers): uploads a file to `kermit.med.yale.internal` in a background daemon thread (non-blocking, so a chunk upload can't stall the next chunk's recording) and deletes the local file only after a confirmed successful upload; a failed upload leaves the file in place for retry.
- Credentials are read from `J_tower_scripts/.kermit_credentials` (`username=`/`password=` lines, `chmod 600`, gitignored) rather than hardcoded in the script — first attempt to write this to `~/.kermit_credentials` was blocked by the environment's permission classifier (writes outside the project directory), so it lives inside the repo instead, ignored via a new `.gitignore` entry.
- Rewrote `frame_trigger_bnc_sync.py`: now prompts interactively for an animal name (dropped the old `sys.argv` animal_name/start_frame/cage-camera-hostname requirements, which don't fit this single-camera bench rig), names chunks `{animal_name}_bucket_{date}`, and uploads+deletes each finished chunk's `.h264` to `Aidan/bucket_videos/{animal_name}` on Kermit (including the final chunk on graceful SIGINT exit). Per user instruction, the `_sync_timestamp.csv` pulse log is intentionally left local/untouched — those pulses are already captured on the ephys/DAQ side separately.
- files touched: `J_tower_scripts/auto_utils.py`, `J_tower_scripts/frame_trigger_bnc_sync.py`, `J_tower_scripts/setup_raspberry_pi.txt`, `.gitignore`, `CLAUDE.md`; `J_tower_scripts/.kermit_credentials` created (gitignored, not committed)

## 2026-12-14 — Implement and bench-test `bucket_video.py` (Option A of the bucket sync plan)
- Pulled `BUCKET_SYNC_PLAN.md` (a v2 draft written by a Claude session on another machine, pushed to the `aschnei9/bucket-camera-control` GitHub remote) describing known video/EEG misalignment problems in the August 2026 bucket recordings and a redesign: per-frame sensor timestamps + a self-identifying random-duration sync pulse, instead of the old pulse-count/frame-count anchor assumption.
- User decided against the plan's KB2040 redundancy layer (Option B) for now — Option A alone (reusing the existing Pi GPIO → Neuralynx BNC line, no new hardware) already addresses every failure mode seen in the real data, including the Pi's own camera-pipeline hang diagnosed earlier.
- Found and corrected a wrong assumption in the plan before writing any code: picamera2's H264Encoder passes `outputframe` a `timestamp` zeroed at the first frame (`ts - encoder.firsttimestamp`), not the absolute `CLOCK_BOOTTIME` value the plan assumed — verified directly against the installed `picamera2` source. Fixed by adding `encoder.firsttimestamp` back in `bucket_video.py`.
- Wrote `bucket_video.py`: a self-identifying random-duration (0.5-2.5s per 10s period) sync pulse on its own thread (independent of frame delivery, so it keeps a real-time record through a camera-side stall); per-frame absolute sensor timestamps (not the old pre_callback queue, which desyncs permanently after a single dropped frame); `America/New_York` filenames (fixes the old hardcoded `America/Chicago` bug); a watchdog thread that hard-exits the process if no frame arrives for `watchdog_timeout_s`, on the premise (confirmed by the earlier 95-minute hang) that an in-process Picamera2 teardown/rebuild isn't a reliable recovery path for a truly wedged camera pipeline.
- Wrote `bucket_video_watchdog.sh`: an external supervisor loop that relaunches only `bucket_video.py` on a non-zero exit, replacing `camera_recording.sh`'s `pkill python3` pattern (which could kill unrelated processes).
- Smoke-tested on real Pi hardware (confirmed no other process held the camera first). Found a real concurrency bug in the existing `auto_utils.upload_file_smb`/`_ensure_kermit_session`: concurrent upload threads (every rotation now fires 2, shutdown fires 4) raced on the lazy SMB session registration, causing intermittent `SpnegoError` auth failures — fixed with a `threading.Lock()` double-checked init, verified clean afterward (0 of 4, then 0 of 6, uploads failed).
- Validated per-frame timestamp quality from a 30s run: 691/692 inter-frame deltas landed within 33,217-33,487us of each other (dead on 30fps); one isolated, self-recovering 2.7s stall was captured correctly (not silently smoothed over) rather than causing a problem. Raised `watchdog_timeout_s` from the plan's suggested 2s to 10s based on this real data, so a benign multi-second stall doesn't trigger an unnecessary restart.
- Ran a 330s test to cross the 300s file-rotation boundary mid-recording: both chunks (video + per-frame CSV) plus the events/sync-edges logs all uploaded cleanly, no leftover files.
- Verified the watchdog/supervisor restart path itself (not just graceful Ctrl+C) via a disposable patched copy that stalls deliberately at frame 50: watchdog fired `os._exit(1)` at ~15s both times (10s grace + ~5s to cross the 10s-no-frame threshold) as expected, and the relaunched process reacquired the camera/GPIO cleanly each time with no leftover-resource conflicts from the hard-killed predecessor.
- Mid-session: the Pi had an actual unclean shutdown (`EXT4-fs: orphan cleanup on readonly fs` in dmesg — ext4 journal replay only happens after a non-graceful poweroff). No persistent systemd journal existed to show what caused it. User confirmed physical connections were fine; root cause undetermined, but almost certainly unrelated to this script (a wedged/crashed Python process doesn't cut power to the whole board). Enabling persistent journald logging (`sudo mkdir -p /var/log/journal && sudo systemctl restart systemd-journald`) was left for the user to run (needs a sudo password this session doesn't have), so a recurrence would actually leave a diagnostic trail.
- Not yet done: the EEG-side pulse-matching/mapping code (plan section 5, lives in the separate `face_demo` repo, deferred until after a real test recording with Cheetah running), the optional LED-in-frame visual check, and real Neuralynx-side wiring confirmation (GPIO21/pin 40 signal is confirmed by the code; pin 39 as the paired ground is the natural/likely choice but unconfirmed by physical continuity check).
- files touched: `J_tower_scripts/auto_utils.py` (added `_kermit_session_lock`), `J_tower_scripts/bucket_video.py` (new), `J_tower_scripts/bucket_video_watchdog.sh` (new)

## 2026-12-15 — Review bucket_video.py against the first real recording (FR)
- Done from the face_demo analysis repo, not on the Pi. EEG: kermit `eegtest/2026-12-15_09-03-36`; video: kermit `bucket_videos/FR` (run 1 09:06-13:23, watchdog restart, run 2 13:24-14:35).
- Alignment works: 0 dropped frames; the run-2 edge log matches the CSC38 code with a 0.33 ms map residual; motion vs pEMG lag stays at ~+0.1 s over 5.4 h (the old f/30 method drifts +1 s/h).
- Problems found (details and fixes in the review doc): edge/event logs are uploaded only on Ctrl+C, so run 1's are still on the Pi; the in-progress file is lost on a watchdog exit; the final file upload was cut off at 15 MiB on kermit; Events.nev recorded no TTL events (the code reached the EEG only via CSC38); the pin is left HIGH on a watchdog exit.
- files touched: `J_tower_scripts/BUCKET_VIDEO_REVIEW_2026-12-15.md` (new), `CHANGE_LOG.md`

## 2026-12-15 — Fix the Pi-side issues from the FR review
- Run 1 ended at 13:24 because of a power dip, not a code bug. dmesg has `Undervoltage detected!` at 13:24:39; the ISP and codec then timed out and the watchdog restarted. `get_throttled` = 0x50000; there were two more dips later in the day. The Pi needs a proper 5.1 V/3 A supply.
- The 14-30-18 file was cut off by an SMB error during upload (`STATUS_NETWORK_NAME_DELETED`), not by the 90 s join timeout. The full local copy was kept and has now been re-uploaded.
- `auto_utils.upload_file_smb_helper`: uploads go to `<name>.part`, the remote size is checked, then the file is renamed to its final name. Up to 3 tries, each after reconnecting. Returns True/False.
- `bucket_video.py`:
  - video and frame CSV are flushed every ~1 s;
  - copies of the events and edges files are uploaded at each 5-min rotation;
  - at startup, files this animal left on disk are uploaded;
  - the watchdog sets the sync pin LOW before exiting;
  - the shutdown upload join timeout is now 300 s.
- Tested with a throwaway animal: SIGKILL after 20 s (CSV flushed, 481 frames), relaunch (all 4 leftovers swept and verified), Ctrl+C (exit 0, all uploads verified). Test data was deleted from the Pi and Kermit. The rotation-time copy upload was not exercised (it needs a 5-min run).
- Uploaded the files left on the Pi to kermit `bucket_videos/FR`: run 1's events/edges, the 13-23-32 chunk + CSV, and the full 14-30-18 h264.
- files touched: `J_tower_scripts/bucket_video.py`, `J_tower_scripts/auto_utils.py`, `CHANGE_LOG.md`
