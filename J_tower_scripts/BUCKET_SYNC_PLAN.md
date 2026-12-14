# Bucket rig: video <-> EEG sync for future recordings (v2)

Status: DRAFT, needs the user's written approval. Written 2026-12-14. Existing recordings are not
touched (their timing errors stay parked, face_demo `docs/bucket.md`).

Copied from the face_demo analysis repo (`plans/bucket-sync-v2.md`), which holds the master copy.

## 1. Current problems: video <-> EEG misalignment in the August 2026 bucket recordings

Recordings: AI1481 (08-11, 08-12, 08-13, 08-18) and AI1623 (08-25 x2, 08-26, 08-27, 08-28):
11 video runs, 10 Neuralynx EEG directories.

### 1.1 How the August setup recorded time

- **Video:** Pi 4B + HQ camera, free-running at a nominal 30 fps.
  - Raw `.h264` with no container, so no frame timestamps in the file. Split into ~5-min files
    (9000-9060 frames each).
  - The only time information is the filename: Pi time to the second, in `America/Chicago`.
  - The `_sync_timestamp.csv` files were opened but never written: **no per-frame timestamps
    exist.**
- **Sync:** the sync line flips once per frame into Neuralynx analog channel CSC38, at 32 kHz.
  - The signal hits the input's limits (about +/-45 mV), with a slow ramp at startup and ringing
    at the end, so finding the pulses needs a custom detector.
  - Detection streams ~1 GB per recording from the server.
  - The code that generated it is not in this repo.
- **Clocks:** nothing keeps the Pi and the Neuralynx PC in step. Filename times run ~3041 s behind
  the Neuralynx clock (fit: 3041.5 s - 0.61 s/day, sd 0.45 s over 10 runs). About 3600 s of that
  is the hardcoded Chicago time zone; the Pi clock itself was ~9 min fast.
- **The pulse-anchor mapping (the analysis's "method 2"):** frame f of a run is placed at
  EEG time = (first pulse of the run's pulse block) + f / 30.000 s. This assumes:
  (a) the pulse block's first pulse is frame 0;
  (b) frames are continuous;
  (c) the rate is exactly 30 fps.
  All three are false somewhere, which is the source of the problems below.

### 1.2 The problems

**P1. A pulse doesn't say which frame it is, or whether that frame was saved.** Pulses keep
coming while frames aren't being written, so the pulse count doesn't match the frame count:

| run | pulses - frames | what happened |
|---|---|---|
| AI1481 08-11 | +8,295 (+4.0%) | pulses continue after the last (cut-short) video file |
| AI1481 08-18 | -83,041 (-18.0%) | pulses run ~2.1 h before the first saved frame; the EEG ends 85 min into the video, with ~2.9 h of video after it |
| AI1623 08-27 (09-58-07) | +62,313 (+13.2%) | a ~1.6 h camera hang (no pulses at EEG 2039-3954 s); pulses ran ~210 s past the last saved frame; this EEG directory holds two video runs |

Three runs end with a cut-short video file while pulses continue for thousands of seconds.

**Consequences:**
- Frame 0 can't be read from the pulses. Each run is matched to a pulse block by searching for
  pulse blocks whose duration fits the video (+/-120/600 s), plus a check on the clock offset.
  The earlier wall-clock pairing gave wrong answers twice: "no video" for a real AI1481 08-11
  window, and a cable snap ~2007 s off on AI1623 08-26.
- AI1481 08-18 can't be placed from pulses at all. It uses a ONE-TIME manual anchor from the
  fitted Pi clock (frame 0 = EEG 7551.5 s), accurate only to about a minute.

**P2. The camera restarts inside runs.** Frames are lost, and pulses pause for 1.3-3.8 s per
restart. Method 2 assumes continuous frames, so every frame after a restart is placed **too early**
by roughly the restart length:

| run | pulse gap(s), EEG s | frames placed early after it |
|---|---|---|
| AI1481 08-12 | 2.32 s @ 4668 | 2.3 s for the remaining ~3 h |
| AI1481 08-12 | 6 gaps, 18.6 s, 15484-15530 | up to 20.7 s, last ~4 min |
| AI1481 08-13 | 2.51 + 3.72 s @ 18986 / 19021 | 2.5 / 6.2 s, last ~5 min |
| AI1623 08-26 | 1.35 s @ 2758; 3.43 s @ 20217 | 1.3 s from 2758 s; 4.7 s from 20217 s |
| AI1623 08-27 09-58-07 | 3.25 s @ 15479 | 3.2 s, last ~1.2 h |

Likely cause: the wrapper's watchdog, which runs `pkill python3` and then relaunches the camera,
and/or write stalls on the SD card during uploads.

**P3. The camera's real rate is 30.005-30.008 fps, not 30.000.** The rate comes from the pulse
totals on the Neuralynx clock and agrees with the Pi filename clock. Assuming 30.000 places frames
progressively **too late**, by ~0.6-1.0 s per hour:
- the motion-vs-pEMG lag grows along every long run: AI1481 08-13 +0.25 -> 5.0 s over 4.7 h;
  08-12 +2.0 s by 3.3 h after its restart; AI1623 08-25 +0.25 -> 1.5 s in 1.3 h;
  08-28 +0.25 -> 1.75 s in 1.3 h;
- about 5-6 s late by the end of 08-13 and 08-26 (6.6 h).

**P4. Coarse and misleading clocks.** Filename times are only to the second. The Neuralynx
header `TimeCreated` comes up to 20 min before the first sample, which once produced a false
"18.5 min clock jump". Only the CSC43 record timestamps give the real time of day.

**P5. Irregular video files.**
- One 0-byte file: `AI1623_bucket_2026-08-26_14-27-41.h264`.
- Cut-short last files: 241-503 frames on 08-12, 08-13, 08-18, 08-25 x2, 08-27 x2, 08-28.
- Short files at restarts: 8520 and 8940 frames.
- One file where the decoder reads one frame fewer (AI1623 08-26 file 10: 9059 of 9060).

Every analysis loop has to handle all of these.

**P6. An analysis-side error that partly cancels P3 (not hardware).** The old DLC and optical-flow
traces drop one frame-to-frame sample at each file boundary. They therefore run one frame earlier
per file, up to 52-79 frames (1.7-2.6 s) by the end of long runs. Fixing this alone makes long runs
slightly worse, because it removes the partial cancellation of P3.

### 1.3 Where it stands (existing recordings)

- **About 1 s right:** scoring videos and scoring-sheet exclusions. They are placed through the
  fitted Pi clock + filename times, which track real elapsed time, including restarts.
- **Off by seconds:** everything placed by method 2 (optical flow, DLC, SuperAnimal, rotor
  ON/OFF fits, `bucket_video_on_eeg/`, alignment plots). Typically 1-6 s, up to ~20 s in the
  minutes after the 08-12 restart burst, and minute-scale on AI1481 08-18.
- **Parked (user, 2026-10-27):** a fix for P2/P3 from the pulses was designed
  (face_demo `plans/bucket-motion-drift-fix.md` section 9). It works only where pulses = frames, which P1
  shows isn't guaranteed. The decision was to fix the recording setup instead (this plan). Details:
  face_demo `docs/bucket.md` ("Video <-> EEG time", "Known timing errors").

### 1.4 What the new setup must guarantee

1. Every saved frame carries its own capture time (fixes P2, P3 and P5).
2. A sync signal that identifies itself and is recorded on both sides, so each frame's time maps
   to EEG time with no guessed anchor (fixes P1 and P4).
3. Independent backups, so no single failure loses the alignment (section 3b).

## 2. Hardware and software (2026-12-14)

- Raspberry Pi 4B + Raspberry Pi HQ Camera v1.0 (IMX477), lights on during recordings. A spare HQ camera.
- Adafruit KB2040 (RP2040, 3.3 V). Digital Lynx SX: free TTL ports. Start order: Cheetah, then camera.
- Scripts: `aschnei9/bucket-camera-control`, `J_tower_scripts/`.
  - `minimal_video.py` matches the August files: `{camera}_{time}.h264`, 30 fps, files split at
    the first keyframe after 300 s, without stopping the camera.
  - Its `_sync_timestamp.csv` is opened but never written.
  - Filenames use `America/Chicago`, one hour behind New Haven. That is most of the "~50 min"
    Pi offset.
  - The shell wrapper restarts the camera with `pkill python3` and still scp's to WashU.
  - Files are written to the SD card (the setup notes show an 18 MB/s `dd` test).
  - Nothing in the repo drives a per-frame output. The August CSC38 toggle came from code that
    isn't committed.
- **Per-frame external triggering is out (user, 2026-12-14: it was tried and the camera only ran at
  its set rate).** The J-tower trigger code (Pico PWM -> `imx296` `trigger_mode`) is for the Global
  Shutter camera. As far as we know, the HQ camera's XVS supports only leader/follower syncing,
  with the follower still running at its own configured rate, not one frame per pulse. The design
  below never triggers the camera: it free-runs and every frame is timestamped. Only a switch to a
  Global Shutter camera would allow true per-pulse triggering, and nothing here needs it.

## 3. Design: random pulse code + per-frame timestamps on the Pi's own clock

A pulse whose duration is random every ~10 s identifies itself. Matching the pulse edges in the
EEG to the same edges logged on the Pi gives an exact Pi-clock -> EEG-clock mapping. Every saved
frame's sensor timestamp then maps to EEG time directly. Dropped frames, restarts, hangs and rate
drift stop mattering, and no anchor is guessed.

**Pi side (new `bucket_video.py`, based on `minimal_video.py`):**
1. HQ camera, `FrameDurationLimits = (33333, 33333)`. Keep the keyframe file split (no camera
   restarts).
2. Per-frame CSV next to each `.h264`: `frame_in_file, frame_global, sensor_ts_us` (the
   `timestamp` argument picamera2 passes to `outputframe`, which comes from the
   libcamera `SensorTimestamp`, CLOCK_BOOTTIME), plus `wall_time` for reference. No
   `pre_callback` queue (it shifts every later timestamp by one after a single dropped frame).
3. Sync code. **Option A (no new parts):** the Pi drives the code on the GPIO already wired to
   the Neuralynx. It gets a new pulse length (0.5-2.5 s random, 10 s period) and logs
   `clock_gettime_ns(CLOCK_BOOTTIME)` right after each GPIO write to `<run>_sync_edges.csv`.
   **Option B:** the KB2040 generates the code (crystal timing, and it keeps running if the Pi
   process dies); the Pi logs the edges it receives. Both log edges on the same clock as the frames.
4. Run start / file start / camera restart / warnings -> `<run>_events.log`. A watchdog restarts
   only the camera process (no `pkill python3`) when no frame has arrived for 2 s, and logs it.
5. Filenames in `America/New_York`; keep the `<animal>_bucket_<time>` pattern.
6. Upload finished files only, with the existing `upload_file_smb()`. Remove the WashU ssh/scp.
   A USB SSD is optional but recommended (SD write stalls are a plausible cause of the hangs).

**Neuralynx side:** the sync line goes to one bit of a free TTL input (-> `Events.nev`, µs
timestamps). 3.3 V should read as high; check it on the first test (no level shifter on hand).
Keep CSC38 as an analog copy if a BNC T is available.

**Check in the video (lights are on):** a visible LED in the camera's view at the bucket rim,
driven by the same code: either the KB2040's onboard RGB LED (no soldering), or an LED + 330 Ω
resistor on the code GPIO.

**Optional later (needs soldering + an SN74LV1T34-type 1.8 -> 5 V shifter):** the HQ camera's XVS
frame pulse into a second TTL bit, on the spare camera first. Not needed for the design above.

## 3b. Redundancy layers (user asked, 2026-12-14)

The KB2040 isn't needed for 30 fps: Pi GPIO timing from Python is typically < 0.1 ms with rare
ms spikes, far below a 33 ms frame, and nothing depends on the frame rate. Its value is a
SECOND, Pi-independent source (crystal timing, survives Pi software crashes and reboots).
Recommended: both A and B below, not one or the other.

| # | Signal | Path | Survives | Precision |
|---|---|---|---|---|
| 1 | Random-length code A from a Pi GPIO + Pi edge log | TTL bit 0 | primary | < 1 ms |
| 2 | Analog copy of code A (BNC T) | CSC channel (like CSC38) | TTL port misconfigured, events not saved | < 1 ms |
| 3 | Saved-frame toggle (Pi GPIO flipped in `outputframe`) | TTL bit 1 | missing frame CSVs; drop count in the EEG | count only (encoder delay of a few ms) |
| 4 | Recording-active level + file-start blip | TTL bit 2 | which file is which; restarts visible | ~ms |
| 5 | Independent code B (KB2040) + LED in view | TTL bit 3 + video pixels | any Pi-side failure or logging bug | 1 frame |
| 6 | Rotor drive signal (if the controller exposes one) | TTL bit 4 / analog | also gives direct rotor ON/OFF | ~1 frame |
| 7 | chrony on the Pi (Ethernet) + Cheetah PC, offsets logged | file times | coarse fallback | 10 ms-1 s |
| 8 | Motion-vs-pEMG lag check (exists) | analysis | final sanity check | ~0.25 s |
| opt | HQ camera XVS frame pulse (1.8 -> 5 V shifter needed) | TTL bit 5 | hardware time per frame | µs |

Also: keep local files on the Pi until the copy on kermit is verified (size/checksum) before deleting.
Bench test: layers 1, 2 and 5 agree; layer 3's count = rows in the frame CSVs.

## 4. Parts

- Option A: nothing new. LED + 330 Ω resistor for the check (or Option B's onboard LED).
- Option B: a STEMMA QT (JST-SH 4-pin) to male-jumper cable. The KB2040's STEMMA QT pins
  (GPIO12/13 + GND + 3.3 V) can serve as GPIO without soldering headers. Jumper wires, a BNC-to-wire
  adapter, and a USB cable (KB2040 powered from the Pi).
- Recommended: a USB SSD for the Pi.

## 5. Analysis side (face_demo, after the first test recording)

- New reader for `Events.nev` TTL bits (or CSC38) -> code edges in EEG µs.
- Match the edge sequences (pulse-duration pattern) -> a piecewise-linear Pi BOOTTIME -> EEG map;
  a residual check < 1 ms.
- Frame EEG times = map(sensor_ts) for every saved frame. This replaces method 2 for new
  recordings only (old recordings keep their pipeline). Frames, flow, DLC and SuperAnimal take
  times from it directly.
- QC figure per run: map residuals, frame-interval histogram (drops), LED-detected code vs EEG code
  (lag should be 0 +/- 1 frame).

## 6. Bench test (before the first mouse)

1 h with no animal: Cheetah first, then the camera. Then confirm:
- the code matches;
- the map residuals are < 1 ms;
- the LED in the video lands on the EEG code within 1 frame at the start AND the end;
- a deliberate `kill` of the camera process mid-test is logged and stays correctly placed after
  restart.

## 7. Decisions for the user

D1. Which redundancy layers (3b)? Recommended: 1-5 + 7 (A from the Pi AND B from the KB2040 + LED);
    6 if the rotor controller exposes a signal; XVS later, optional.
D2. Should I draft the new `bucket_video.py` + wrapper in `bucket-camera-control` (you review,
    push and deploy)?
D3. Optional: copy the August scripts off the Pi (`~/Desktop/J_tower_scripts`), only to explain
    the old data. Nothing above depends on them.
