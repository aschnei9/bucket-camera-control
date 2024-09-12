import time
import csv
import sys
import RPi.GPIO as GPIO
from picamera2 import Picamera2
from picamera2.encoders import H264Encoder
from picamera2.outputs import Output
from auto_utils import get_hostname, get_str_now, write_log

sync_pin = 21
file_duration = 300 # 5 mins
frame_rate = 60  # fps
frame_ts_queue = []
last_frame_ts = None  # Last frame timestamp for checking dropped frames
dropped_frame_threshold = 1.5 * (1 / frame_rate)  # Allow some margin (1.5x the expected time)
frame_count = -1
try:
    if len(sys.argv) < 3:
        raise ValueError("Please provide both animal_name and start_frame.")
    animal_name = sys.argv[1].strip()
    start_frame = sys.argv[2].strip()
    if not animal_name or not start_frame:
        raise ValueError("animal_name or start_frame is empty. Please provide a valid start frame.")
    try:
        start_frame = int(start_frame)
    except ValueError:
        raise ValueError("start_frame must be an integer.")
    print(f"Animal Name: {animal_name}")
    print(f"Start Frame: {start_frame}")
    frame_count = start_frame
except ValueError as e:
    print(f"Error: {e}")
    sys.exit(1)

def get_time_stamp(request):
    global frame_ts_queue
    frame_ts_queue.append(time.time())

# def get_time_stamp(request):
#     global last_frame_ts, dropped_frame_threshold
#     current_frame_ts = time.time()
#     if last_frame_ts is not None:
#         time_diff = current_frame_ts - last_frame_ts
#         if time_diff > dropped_frame_threshold:
#             print(f"Dropped frame detected! Time since last frame: {time_diff:.4f} seconds")
#             write_log(log_file, f"Dropped frame at frame {frame_count + 1}, time difference: {time_diff:.4f}\n")
#     last_frame_ts = current_frame_ts

def graceful_exit(picam2, output_class):
    if picam2:
        picam2.stop_recording()
    GPIO.cleanup()
    print("Exiting python recording...")
    time.sleep(6) # makes sure that the files are done writing before closing it
    output_class.vidfile.close()
    output_class.tsfile.close()
    exit(0)

class SplitFileOutput(Output):
    def __init__(self, animal_name, camera, duration):
        super().__init__()
        self.animal_name = animal_name
        self.camera = camera
        self.duration = duration  # Duration in seconds for each file
        self._start_new_recording()

    def _start_new_recording(self):
        self.file_start_time = time.time()
        fname_base = f"{self.animal_name}-{self.camera}_{get_str_now()}"
        self.tsfile = open(f'{fname_base}_sync_timestamp.csv', 'w')
        self.vidfile = open(f'{fname_base}.h264', 'wb')
        self.csv_writer = csv.writer(self.tsfile)
        self.csv_writer.writerow(["timestamp", "sync_pin", "frame_count"])

    def outputframe(self, frame, keyframe=True, timestamp=None):
        if keyframe and (time.time() - self.file_start_time >= self.duration):
            print(len(frame_ts_queue))
            self.vidfile.close()
            self.tsfile.close()
            self._start_new_recording()
        frame_ts = frame_ts_queue.pop(0)
        global frame_count
        frame_count += 1
        self.csv_writer.writerow([frame_ts, GPIO.input(sync_pin), frame_count])
        self.vidfile.write(frame)

try:
    GPIO.setmode(GPIO.BCM)
    GPIO.setup(sync_pin, GPIO.IN)
except ValueError as e:
    print("Did you reinstall the new (not old) rpi-lgpio package?")
    print("Or did you clean up the last GPIO pin session?")
    print(f"Error: {e}")
    sys.exit(1)

picam2 = Picamera2()
config = picam2.create_video_configuration()
config["controls"]["ColourGains"] = (1.0, 1.5)
config['buffer_count'] = 30

# frame_duration_limit = 1000000 // frame_rate
# config["controls"]["FrameDurationLimits"] = (frame_duration_limit, frame_duration_limit)
# config["controls"]["ColourGains"] = (1.0, 1.5)

picam2.configure(config)
picam2.pre_callback = get_time_stamp

device = get_hostname()
cage_num, camera = device.split("-")
log_file = f"log_{device}_{get_str_now()}.txt"
ts_upload = f"/media/bs001r/watchtower_tmp/{animal_name}/{camera}_video_timestamps"
vid_upload = f"/media/bs001r/watchtower_tmp/{animal_name}/{camera}_videos"

encoder = H264Encoder(bitrate=10000000)
output = SplitFileOutput(animal_name, camera, file_duration)
try:
    picam2.start_recording(encoder, output)
    while True:
        write_log(log_file, f"{get_str_now()} at frame: {frame_count}\n")
        time.sleep(500)
except KeyboardInterrupt:
    graceful_exit(picam2, output)
