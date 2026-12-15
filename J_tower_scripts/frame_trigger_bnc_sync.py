import time
import csv
import sys
import RPi.GPIO as GPIO
from picamera2 import Picamera2
from picamera2.encoders import H264Encoder
from picamera2.outputs import Output
from auto_utils import get_str_now, write_log, upload_file_smb

'''
Same video/CSV recording as frame_trigger_continuous_video.py, but sync_pin is an
OUTPUT here instead of an INPUT: there is no Pico driving it. This Pi generates one
pulse per captured frame (a level toggle, held for a full frame period) and sends it
out over sync_pin to a BNC patch board feeding an ephys/DAQ system, so every frame
gets an independent timestamp on the ephys clock.

The camera itself is not, and cannot be, triggered by this pulse - the imx477 sensor
has no external-trigger input. Frames are captured free-running; the pulse marks
"a frame was just delivered to this process," with a few ms of software/OS latency
behind the sensor's actual exposure. That latency is the precision floor here.

Each finished 5-minute video chunk is uploaded to the Kermit SMB share and then
deleted locally (see auto_utils.upload_file_smb). The sync_timestamp CSV (frame
pulse log) is kept local only - the pulses themselves are already logged by the
ephys/DAQ side, so this file isn't duplicated onto Kermit.
'''

sync_pin = 21
file_duration = 300 # 5 mins
frame_ts_queue = []
frame_count = -1

animal_name = ""
while not animal_name:
    animal_name = input("Animal name: ").strip()

log_file = f"log_{animal_name}_{get_str_now()}.txt"
kermit_dest = f"Aidan/bucket_videos/{animal_name}"

def graceful_exit(picam2, output_class):
    if picam2:
        picam2.stop_recording()
    GPIO.cleanup()
    print("Exiting python recording...")
    time.sleep(6) # makes sure that the files are done writing before closing it
    output_class.vidfile.close()
    output_class.tsfile.close()
    upload_file_smb(output_class.vidfile.name, log_file, kermit_dest)
    exit(0)

class SplitFileOutput(Output):
    def __init__(self, animal_name, duration):
        super().__init__()
        self.animal_name = animal_name
        self.duration = duration  # Duration in seconds for each file
        self._start_new_recording()

    def _start_new_recording(self):
        self.file_start_time = time.time()
        fname_base = f"{self.animal_name}_bucket_{get_str_now()}"
        self.tsfile = open(f'{fname_base}_sync_timestamp.csv', 'w')
        self.vidfile = open(f'{fname_base}.h264', 'wb')
        self.csv_writer = csv.writer(self.tsfile)
        self.csv_writer.writerow(["timestamp", "sync_pin_state", "frame_count"])

    def outputframe(self, frame, keyframe=True, timestamp=None, packet=None, audio=None): # for the newer raspberry pi software
        if keyframe and (time.time() - self.file_start_time >= self.duration):
            finished_vidfile = self.vidfile.name
            self.vidfile.close()
            self.tsfile.close()
            upload_file_smb(finished_vidfile, log_file, kermit_dest)
            self._start_new_recording()
        frame_ts, pin_state = frame_ts_queue.pop(0)
        global frame_count
        frame_count += 1
        self.csv_writer.writerow([frame_ts, pin_state, frame_count])
        self.vidfile.write(frame)

sync_pin_state = GPIO.LOW

def pulse_out(request):
    ''' pre_callback: fires as soon as picamera2 delivers a frame, before encoding.
    Toggling here (rather than in outputframe, which only runs after H264 encoding
    finishes) keeps the pulse as close as possible to the actual frame-delivery time. '''
    global sync_pin_state
    sync_pin_state = GPIO.HIGH if sync_pin_state == GPIO.LOW else GPIO.LOW
    GPIO.output(sync_pin, sync_pin_state)
    frame_ts_queue.append((time.time(), sync_pin_state))

try:
    GPIO.setmode(GPIO.BCM)
    GPIO.setup(sync_pin, GPIO.OUT, initial=GPIO.LOW)
except ValueError as e:
    print("Did you reinstall the new (not old) rpi-lgpio package?")
    print("Or did you clean up the last GPIO pin session?")
    print(f"Error: {e}")
    sys.exit(1)

picam2 = Picamera2()
config = picam2.create_video_configuration()
config["controls"]["ColourGains"] = (1.0, 1.5)
config['buffer_count'] = 30

picam2.configure(config)
picam2.pre_callback = pulse_out

encoder = H264Encoder(bitrate=2000000) # birate is 2mb/s => good enough
output = SplitFileOutput(animal_name, file_duration)
try:
    picam2.start_recording(encoder, output)
    while True:
        time.sleep(1)
except KeyboardInterrupt:
    graceful_exit(picam2, output)
