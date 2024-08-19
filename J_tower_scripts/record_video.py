import time
import csv
import sys
import RPi.GPIO as GPIO
from picamera2 import Picamera2
from picamera2.encoders import H264Encoder
from auto_utils import get_str_now

frame_rate = 60 # fps
start_pin, sync_pin = 20, 21
this_frame_ts = -1
record_duration = int(sys.argv[1])
record_out_base = sys.argv[2] # filename base

def get_time_stamp(request):
    global this_frame_ts
    this_frame_ts = time.time()

def write_time_stamp(request):
    global frame_count
    global sync_pin
    global writer
    global this_frame_ts
    frame_count += 1
    writer.writerow([this_frame_ts, GPIO.input(sync_pin), frame_count])

def graceful_exit(out_csv, picam2):
    if picam2:
        picam2.stop_recording()
    GPIO.cleanup()
    print("Exiting python recording...")
    time.sleep(1) # makes sure that the timestamp file finish writing before closing it
    if out_csv:
        out_csv.close()
    exit(0)

GPIO.setmode(GPIO.BCM)
GPIO.setup(sync_pin, GPIO.IN)

picam2 = Picamera2()
config = picam2.create_video_configuration()
frame_duration_limit = 1000000 // frame_rate
config["controls"]["FrameDurationLimits"] = (frame_duration_limit, frame_duration_limit)
config["controls"]["ColourGains"] = (1.0, 1.5)
picam2.configure(config)
picam2.pre_callback = get_time_stamp
picam2.post_callback = write_time_stamp
encoder = H264Encoder(bitrate=10000000)

frame_count = 0
try:
    print(f"recording started at {record_out_base}")
    out_csv = open(f"{record_out_base}_sync_timestamp.csv", 'w', newline = "\n")
    writer = csv.writer(out_csv)
    writer.writerow(["timestamp", "sync_pin", "frame_count"])
    picam2.start_recording(encoder, f"{record_out_base}.h264")
    time.sleep(record_duration)
    print(f"Ended at {get_str_now()}")
    graceful_exit(out_csv, picam2)
except KeyboardInterrupt:
    graceful_exit(out_csv, picam2)

