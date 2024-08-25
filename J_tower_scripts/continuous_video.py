import time
import csv
import sys
import RPi.GPIO as GPIO
from picamera2 import Picamera2
from picamera2.encoders import H264Encoder
from picamera2.outputs import Output
from auto_utils import get_hostname, get_str_now, upload_file, write_log

frame_rate = 60 # fps
sync_pin = 21
start_frame = int(sys.argv[1])

GPIO.setmode(GPIO.BCM)
GPIO.setup(sync_pin, GPIO.IN)

picam2 = Picamera2()
config = picam2.create_video_configuration()
frame_duration_limit = 1000000 // frame_rate
config["controls"]["FrameDurationLimits"] = (frame_duration_limit, frame_duration_limit)
config["controls"]["ColourGains"] = (1.0, 1.5)
picam2.configure(config)
encoder = H264Encoder(bitrate=10000000)

device = get_hostname()
cage_num, camera = device.split("-")
ts_upload = f"/media/bs001r/watchtower_tmp/{cage_num}/{camera}_video_timestamps"
vid_upload = f"/media/bs001r/watchtower_tmp/{cage_num}/{camera}_videos"
log_file = f"log_{device}_{get_str_now()}.txt"

def graceful_exit(picam2, output_class):
    if picam2:
        picam2.stop_recording()
    GPIO.cleanup()
    print("Exiting python recording...")
    time.sleep(1) # makes sure that the files are done writing before closing it
    output_class.vidfile.close()
    output_class.tsfile.close()
    exit(0)

class SplitFileOutput(Output):
    def __init__(self, duration=300):
        super().__init__()
        global start_frame
        self.duration = duration  # Duration in seconds for each file
        self.current_time = time.time()
        self.filename_base = self._update_filename_base()
        self.vidfile = open(self._video_filename(), 'wb')
        self.tsfile = open(self._timestamp_filename(), 'w')
        self.csv_writer = csv.writer(self.tsfile)
        self.frame_count = start_frame

    def _update_filename_base(self):
        return f"{get_hostname()}_{get_str_now()}"

    def _video_filename(self):
        return f'{self.filename_base}.h264'

    def _timestamp_filename(self):
        return f'{self.filename_base}_sync_timestamp.csv'

    def outputframe(self, frame, keyframe=True, timestamp=None):
        if keyframe and (time.time() - self.current_time >= self.duration):
            self.vidfile.close()
            upload_file(self._video_filename(), log_file, vid_upload)
            self.tsfile.close()
            upload_file(self._timestamp_filename(), log_file, ts_upload)
            self.filename_base = self._update_filename_base()
            self.tsfile = open(self._timestamp_filename(), 'w')
            self.csv_writer = csv.writer(self.tsfile)
            self.csv_writer.writerow(["timestamp", "sync_pin", "frame_count"])
            self.vidfile = open(self._video_filename(), 'wb')
            self.current_time = time.time()
        self.frame_count += 1
        self.vidfile.write(frame)
        self.csv_writer.writerow([time.time(), GPIO.input(sync_pin), self.frame_count])

output = SplitFileOutput()
try:
    picam2.start_recording(encoder, output)
    while True:
        time.sleep(60)
        write_log(log_file, f"alive at {get_str_now()}\n")
except KeyboardInterrupt:
    graceful_exit(picam2, output)
