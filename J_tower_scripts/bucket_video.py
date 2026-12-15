import csv
import glob
import os
import random
import sys
import threading
import time
from datetime import datetime

import pytz
import RPi.GPIO as GPIO
from picamera2 import Picamera2
from picamera2.encoders import H264Encoder
from picamera2.outputs import Output

from auto_utils import write_log, upload_file_smb

'''
Bucket rig video/EEG sync recorder (v1, implementing BUCKET_SYNC_PLAN.md section 3, "Option A").

Differences from the old frame_trigger_bnc_sync.py this replaces:

- Per-frame time comes from picamera2's own SensorTimestamp (the `timestamp` arg the encoder
  passes to outputframe), not a pre_callback queue -- a single dropped frame can no longer
  desync every later frame's logged time from its actual capture time.
- picamera2 zeroes that `timestamp` at the first frame (encoder._timestamp does
  `ts - self.firsttimestamp`), so it is NOT the absolute CLOCK_BOOTTIME value the original
  plan assumed. We add `encoder.firsttimestamp` back to recover an absolute, microsecond
  CLOCK_BOOTTIME timestamp that's directly comparable to the sync pulse edges below (also
  logged on CLOCK_BOOTTIME).
- The sync pulse is a self-identifying code (a new random-length pulse every ~10s) generated
  on its own thread, independent of frame delivery -- so it keeps a continuous, matchable
  record of real time even through a camera-side stall, rather than silently going quiet
  exactly when something's wrong (the old per-frame toggle did: it was driven by the same
  frame callback that can hang).
- A watchdog thread hard-exits the process if no frame has arrived for WATCHDOG_TIMEOUT_S.
  We deliberately don't try to tear down and rebuild the Picamera2 object in-process to
  recover: we hit a real multi-hour camera hang earlier (process alive, ~17% CPU, zero new
  frames) that only cleared on a full process kill, so a hard exit + external supervisor
  relaunch (see bucket_video_watchdog.sh) is the recovery path, not an in-process retry.

Crash recovery (added after the 2026-12-15 FR review, BUCKET_VIDEO_REVIEW_2026-12-15.md):
- Video and per-frame CSV are flushed about once a second, so a hard exit loses at most ~1s.
- The run's events log and sync-edges CSV are uploaded as copies (local kept) at every chunk
  rotation, so Kermit always has them up to the last rotation even if the run dies.
- On startup, any files this animal left behind locally (a hard-killed run's last chunk and
  its edges/events files, or uploads that failed) are uploaded before recording begins.
- The watchdog drives the sync pin LOW before its hard exit.
'''

sync_pin = 21  # BCM -- same physical BNC connection as the old frame_trigger_bnc_sync.py
file_duration = 300  # 5 min, same split cadence as the old script
frame_rate = 30
pulse_period_s = 10.0
pulse_duration_range_s = (0.5, 2.5)
watchdog_timeout_s = 10.0  # a 30s smoke test already showed one isolated, recoverable 2.7s
# camera stall that resolved on its own with no help needed -- 2s (the plan's original
# suggestion) would have force-restarted the whole process over something that wasn't
# actually broken. 10s has comfortable margin above that while still being nowhere near
# the ~95-minute real hang this needs to catch.
watchdog_grace_s = 10.0  # ignore the watchdog until the camera has had time to actually start
flush_every_n_frames = frame_rate  # ~1s of data at risk on a hard exit
shutdown_upload_timeout_s = 300  # uploads retry up to 3x, so allow minutes, not seconds

eastern = pytz.timezone('America/New_York')  # fixes the old script's hardcoded Chicago bug


def get_str_now():
    return datetime.now(eastern).strftime("%Y-%m-%d_%H-%M-%S")


if len(sys.argv) > 1 and sys.argv[1].strip():
    animal_name = sys.argv[1].strip()
else:
    animal_name = ""
    while not animal_name:
        animal_name = input("Animal name: ").strip()

run_id = f"{animal_name}_{get_str_now()}"
log_file = f"log_{run_id}.txt"
events_file = f"{run_id}_events.log"
edges_file = f"{run_id}_sync_edges.csv"
kermit_dest = f"Aidan/bucket_videos/{animal_name}"

last_frame_monotonic = time.monotonic()
stop_event = threading.Event()


def log_event(msg):
    write_log(events_file, f"{get_str_now()} {msg}\n")


def pulse_worker():
    ''' Self-identifying sync code: a HIGH pulse of random duration once per pulse_period_s,
    logged on CLOCK_BOOTTIME so it's directly comparable to frame timestamps below, and later
    matchable (by its pulse-duration pattern) to the same code recorded on the ephys side. '''
    with open(edges_file, 'w', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(["boottime_ns", "pin_state"])
        while not stop_event.is_set():
            duration = random.uniform(*pulse_duration_range_s)
            GPIO.output(sync_pin, GPIO.HIGH)
            writer.writerow([time.clock_gettime_ns(time.CLOCK_BOOTTIME), 1])
            f.flush()
            stop_event.wait(duration)
            GPIO.output(sync_pin, GPIO.LOW)
            writer.writerow([time.clock_gettime_ns(time.CLOCK_BOOTTIME), 0])
            f.flush()
            stop_event.wait(max(0.0, pulse_period_s - duration))


def watchdog_worker():
    time.sleep(watchdog_grace_s)
    while not stop_event.is_set():
        if time.monotonic() - last_frame_monotonic > watchdog_timeout_s:
            log_event(f"WATCHDOG: no frame for >{watchdog_timeout_s}s, exiting for supervisor restart")
            try:
                GPIO.output(sync_pin, GPIO.LOW)
            except Exception:
                pass
            os._exit(1)  # hard exit -- let the external wrapper relaunch cleanly
        time.sleep(0.5)


class SplitFileOutput(Output):
    def __init__(self, encoder, animal_name, duration):
        super().__init__()
        self.encoder = encoder
        self.animal_name = animal_name
        self.duration = duration
        self.frame_global = -1
        self._start_new_recording()

    def _start_new_recording(self):
        self.file_start_time = time.time()
        self.frame_in_file = -1
        fname_base = f"{self.animal_name}_bucket_{get_str_now()}"
        self.tsfile = open(f'{fname_base}_sync_timestamp.csv', 'w', newline='')
        self.vidfile = open(f'{fname_base}.h264', 'wb')
        self.csv_writer = csv.writer(self.tsfile)
        self.csv_writer.writerow(["frame_in_file", "frame_global", "sensor_boottime_us", "wall_time"])

    def outputframe(self, frame, keyframe=True, timestamp=None, packet=None, audio=None):
        global last_frame_monotonic
        last_frame_monotonic = time.monotonic()
        if keyframe and (time.time() - self.file_start_time >= self.duration):
            finished_vidfile = self.vidfile.name
            finished_tsfile = self.tsfile.name
            self.vidfile.close()
            self.tsfile.close()
            upload_file_smb(finished_vidfile, log_file, kermit_dest)
            upload_file_smb(finished_tsfile, log_file, kermit_dest)
            # copies, not moves: these files are still being appended to by this run
            upload_file_smb(events_file, log_file, kermit_dest, remove=False)
            upload_file_smb(edges_file, log_file, kermit_dest, remove=False)
            self._start_new_recording()
        self.frame_in_file += 1
        self.frame_global += 1
        sensor_boottime_us = (self.encoder.firsttimestamp + timestamp) if timestamp is not None else ""
        self.csv_writer.writerow([self.frame_in_file, self.frame_global, sensor_boottime_us, time.time()])
        self.vidfile.write(frame)
        if self.frame_global % flush_every_n_frames == 0:
            self.tsfile.flush()
            self.vidfile.flush()


def graceful_exit(picam2, output, pulse_thread):
    stop_event.set()
    pulse_thread.join(timeout=2)
    try:
        picam2.stop_recording()
    except Exception as e:
        log_event(f"stop_recording() raised during shutdown: {e}")
    GPIO.cleanup()
    time.sleep(2)  # let in-flight writes land before closing
    output.vidfile.close()
    output.tsfile.close()
    # upload_file_smb's threads are daemons: sys.exit(0) would kill any still in flight
    # instead of waiting for them, silently dropping the file mid-transfer. join() each one
    # (90s is generous for a 5-min chunk over SMB) so a final upload actually completes.
    upload_threads = [
        upload_file_smb(output.vidfile.name, log_file, kermit_dest),
        upload_file_smb(output.tsfile.name, log_file, kermit_dest),
        upload_file_smb(events_file, log_file, kermit_dest),
        upload_file_smb(edges_file, log_file, kermit_dest),
    ]
    for t in upload_threads:
        t.join(timeout=shutdown_upload_timeout_s)
    print("Exiting bucket_video recording...")
    sys.exit(0)


try:
    GPIO.setmode(GPIO.BCM)
    GPIO.setup(sync_pin, GPIO.OUT, initial=GPIO.LOW)
except ValueError as e:
    print("Did you reinstall the new (not old) rpi-lgpio package?")
    print("Or did you clean up the last GPIO pin session?")
    print(f"Error: {e}")
    sys.exit(1)

def sweep_leftover_files():
    ''' Upload files a previous run of this animal left on disk. Must run before this run
    creates any files of its own. Doesn't block recording; uploads continue in background. '''
    patterns = [f"{animal_name}_bucket_*.h264", f"{animal_name}_bucket_*_sync_timestamp.csv",
                f"{animal_name}_[0-9][0-9][0-9][0-9]-*_events.log",
                f"{animal_name}_[0-9][0-9][0-9][0-9]-*_sync_edges.csv"]
    leftovers = sorted({f for p in patterns for f in glob.glob(p)})
    for f in leftovers:
        upload_file_smb(f, log_file, kermit_dest)
    return leftovers


leftovers = sweep_leftover_files()
log_event(f"Starting run {run_id}")
if leftovers:
    log_event(f"Uploading {len(leftovers)} leftover file(s) from earlier runs: {', '.join(leftovers)}")
    print(f"Uploading {len(leftovers)} leftover file(s) from earlier runs in the background")

pulse_thread = threading.Thread(target=pulse_worker, daemon=True)
pulse_thread.start()

watchdog_thread = threading.Thread(target=watchdog_worker, daemon=True)
watchdog_thread.start()

picam2 = Picamera2()
config = picam2.create_video_configuration()
config["controls"]["ColourGains"] = (1.0, 1.5)
config["controls"]["FrameDurationLimits"] = (1_000_000 // frame_rate, 1_000_000 // frame_rate)
config['buffer_count'] = 30
picam2.configure(config)

encoder = H264Encoder(bitrate=2000000)
output = SplitFileOutput(encoder, animal_name, file_duration)

try:
    picam2.start_recording(encoder, output)
    log_event("Camera recording started")
    while True:
        time.sleep(1)
except KeyboardInterrupt:
    graceful_exit(picam2, output, pulse_thread)
