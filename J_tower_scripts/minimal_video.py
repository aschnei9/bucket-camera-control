import time
import sys
from picamera2 import Picamera2
from picamera2.encoders import H264Encoder
from picamera2.outputs import Output
from datetime import datetime
import socket
import pytz
import time

timezone = pytz.timezone('America/Chicago')
file_duration = 300 # 5 mins
frame_rate = 30  # fps

def get_str_now():
    current_time = datetime.now(timezone)
    str_time = current_time.strftime("%Y-%m-%d_%H-%M-%S")
    return str_time

def write_log(log_file, msg):
    with open(log_file, 'a') as file:
        file.write(msg)

try:
    if len(sys.argv) < 2:
        raise ValueError("Please provide camera name.")
    camera = sys.argv[1].strip()
    if not camera:
        raise ValueError("camera is empty. Please provide a valid camera name.")
    print(f"Camera Name: {camera}")
except ValueError as e:
    print(f"Error: {e}")
    sys.exit(1)

class SplitFileOutput(Output):
    def __init__(self, camera, duration):
        super().__init__()
        self.camera = camera
        self.duration = duration  # Duration in seconds for each file
        self._start_new_recording()

    def _start_new_recording(self):
        self.file_start_time = time.time()
        fname_base = f"{self.camera}_{get_str_now()}"
        self.tsfile = open(f'{fname_base}_sync_timestamp.csv', 'w')
        self.vidfile = open(f'{fname_base}.h264', 'wb')

    def outputframe(self, frame, keyframe=True, timestamp=None):
        if keyframe and (time.time() - self.file_start_time >= self.duration):
            self.vidfile.close()
            self._start_new_recording()
        self.vidfile.write(frame)

picam2 = Picamera2()
config = picam2.create_video_configuration()

frame_duration_limit = 1000000 // frame_rate
config["controls"]["FrameDurationLimits"] = (frame_duration_limit, frame_duration_limit)

picam2.configure(config)

log_file = f"log_{camera}_{get_str_now()}.txt"

encoder = H264Encoder(bitrate=10000000)
output = SplitFileOutput(camera, file_duration)
try:
    picam2.start_recording(encoder, output)
    while True:
        time.sleep(5)
except KeyboardInterrupt:
    picam2.stop_recording()
