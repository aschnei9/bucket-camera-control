import time
import csv
import RPi.GPIO as GPIO
from picamera2 import Picamera2
from picamera2.encoders import H264Encoder
from auto_utils import get_hostname, get_str_now, upload_file

frame_rate = 60 # fps
start_pin = 20
sync_pin = 21
this_frame_ts = -1
vid_files = []
ts_files = []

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

def record_video(video_file, time_stamp_file, pi_camera, pi_encoder, record_len = 1800): # seconds, 30 minutes videos
    global out_csv
    global writer
    global frame_count
    out_csv = open(time_stamp_file, 'w', newline = "\n")
    writer = csv.writer(out_csv)
    writer.writerow(["timestamp", "sync_pin", "frame_count"])
    frame_count = 0
    picam2.pre_callback = get_time_stamp
    picam2.post_callback = write_time_stamp
    pi_camera.start_recording(pi_encoder, video_file)
    time.sleep(record_len)
    pi_camera.stop_recording()
    out_csv.close()

GPIO.setmode(GPIO.BCM)
GPIO.setup(start_pin, GPIO.IN)
GPIO.setup(sync_pin, GPIO.IN)

picam2 = Picamera2()
config = picam2.create_video_configuration()
frame_duration_limit = 1000000 // frame_rate
config["controls"]["FrameDurationLimits"] = (frame_duration_limit, frame_duration_limit)
config["controls"]["ColourGains"] = (1.0, 1.5)
picam2.configure(config)
encoder = H264Encoder(bitrate=10000000)

print(f"waiting for the start signal at pin {start_pin}")

device = get_hostname()
cage_num = device.split("-")[0]
upload_root = f"/media/bs001r/watchtower_tmp/{cage_num}"
print(f"I am {device}, and I will upload my videos to {upload_root}")

wait_count = 0
try:
    while True:
        time.sleep(1)
        start_status = GPIO.input(start_pin)
        wait_count += 1
        if wait_count < 30:
            if wait_count%6 == 0:
                print(f"waiting, now is {get_str_now()}, start_pin status: {start_status}")
        else:
            if wait_count%60 == 0:
                print(f"waiting, now is {get_str_now()}, start_pin status: {start_status}")
        if start_status == 1:
            wait_count = 0
            now = get_str_now()
            print(f"recording started at {now}")
            ts_file = f"{device}_{now}_sync_timestamp.csv"
            vid_file = f"{device}_{now}.h264"
            record_video(vid_file, ts_file, picam2, encoder)
            upload_file(ts_file, f"{upload_root}/video_timestamps/.")
            upload_file(vid_file, f"{upload_root}/videos/.")
            print(f"Ended at {get_str_now()}")
except KeyboardInterrupt:
    picam2.stop_recording()
    out_csv.close()
    GPIO.cleanup()
    print("Exiting program...")

