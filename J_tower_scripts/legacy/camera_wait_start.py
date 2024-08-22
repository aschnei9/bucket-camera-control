import time
import RPi.GPIO as GPIO
from auto_utils import get_hostname, get_str_now

start_pin = 20
GPIO.setmode(GPIO.BCM)
GPIO.setup(start_pin, GPIO.IN)

wait_count = 0
device = get_hostname()

def write_log(msg):
    with open("log.txt", 'a') as file:
        file.write(msg)

try:
    while True:
        time.sleep(0.5)
        start_status = GPIO.input(start_pin)
        wait_count += 1
        now = get_str_now()
        msg = f"waiting, now is {now}, start_pin status: {start_status}\n"
        if wait_count < 30:
            if wait_count%6 == 0:
                write_log(msg)
        elif wait_count%60 == 0:
            write_log(msg)
        if start_status == 1:
            GPIO.cleanup()
            print(f"{device}_{now}") # taken by record_video.py as variable: "record_out_base"
            break
except KeyboardInterrupt:
    GPIO.cleanup()

