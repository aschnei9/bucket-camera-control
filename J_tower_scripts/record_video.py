import time
import csv
import sys
import RPi.GPIO as GPIO
from picamera2 import Picamera2
from picamera2.encoders import H264Encoder
from auto_utils import get_hostname, get_str_now

frame_rate = 60 # fps
start_pin, sync_pin = 20, 21
this_frame_ts = -1
record_duration = sys.argv[1]

print(record_duration)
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
    if out_csv:
        out_csv.close()
    if picam2:
        picam2.stop_recording()
    GPIO.cleanup()
    print("Exiting python recording...")
    exit(0)

GPIO.setmode(GPIO.BCM)
GPIO.setup(start_pin, GPIO.IN)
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
device = get_hostname()

wait_count, frame_count = 0, 0
out_csv, picam2 = None, None
try:
    while True:
        start_status = GPIO.input(start_pin)
        wait_count += 1
        if wait_count < 30:
            if wait_count%6 == 0:
                print(f"waiting, now is {get_str_now()}, start_pin status: {start_status}")
        else:
            if wait_count%60 == 0:
                print(f"waiting, now is {get_str_now()}, start_pin status: {start_status}")
        if start_status == 1:
            now = get_str_now()
            print(f"recording started at {now}")
            out_csv = open(f"{device}_{now}_sync_timestamp.csv")
            writer = csv.writer(out_csv)
            writer.writerow(["timestamp", "sync_pin", "frame_count"])
            picam2.start_recording(encoder, f"{device}_{now}.h264")
            time.sleep(record_duration)
            print(f"Ended at {get_str_now()}")
            graceful_exit(out_csv, picam2)
except KeyboardInterrupt:
    graceful_exit(out_csv, picam2)

