from smbus2 import SMBus
import time
import RPi.GPIO as GPIO
import csv
from auto_utils import validate_rungs, get_hostname, get_str_now, upload_file, reset_mpr121

sample_freq = 1000 # Hz
step_time = 1/sample_freq
out_csv = None

beam_left, beam_middle, beam_right = 7, 8, 9 # facing 0x5A
light_pin = 10
sync_pin = 19
start_pin = 20

device = get_hostname()
cage_num = device.split("-")[0]
upload_root = f"/media/bs001r/watchtower_tmp/{cage_num}"
print(f"I am {device}, and I will upload my csv to {upload_root}")

reset_mpr121(0x5B)
# validate_rungs(0x5B, "B")
reset_mpr121(0x5A)
# validate_rungs(0x5A, "A")
print("MPR121 reset to desired settings.")

'''
The columns for the output csv is:
0. timestamp -> wall time
1. state machine (1,2,3)
2. 0x5a
3. 0x5b
4. pico pi sync pulse
'''
def record_digital(out_file, sampling_duration = 1800): # seconds, 30 minutes
    global out_csv
    cur_row = [0] * 6
    too_slow, too_quick, nrow = 0, 0, 0
    out_csv = open(out_file, 'w', newline = "\n") # {}
    writer = csv.writer(out_csv)
    writer.writerow(["timestamp", "sync_pin", "beam_state", "0x5A_touch", "0x5B_touch", "light_state"])
    begintime = time.time()
    deadline = begintime + step_time
    endtime = begintime + sampling_duration
    while cur_row[0] < endtime:
        cur_row[0] = time.time()
        if cur_row[0] < begintime: # sampling quite quickly, going ahead of sampling_freq
            too_quick += 1
            continue
        elif cur_row[0] > deadline:
            too_slow += 1
            cur_row[3] = -1
            cur_row[4] = -1
        else:
            cur_row[3] = i2c_bus.read_word_data(0x5A, 0x00)
            cur_row[4] = i2c_bus.read_word_data(0x5B, 0x00)
        cur_row[1] = GPIO.input(sync_pin)
        cur_row[2] = (GPIO.input(beam_left) << 2) | (GPIO.input(beam_middle) << 1) | (GPIO.input(beam_right))
        cur_row[5] = GPIO.input(light_pin)
        writer.writerow(cur_row)
        nrow += 1
        begintime += step_time
        deadline += step_time
    out_csv.close()
    print(too_quick, too_slow, sampling_duration * sample_freq, nrow)

GPIO.setmode(GPIO.BCM)
GPIO.setup(sync_pin, GPIO.IN, pull_up_down=GPIO.PUD_DOWN)
GPIO.setup(light_pin, GPIO.IN)
GPIO.setup(start_pin, GPIO.IN)
GPIO.setup(beam_left, GPIO.IN, pull_up_down=GPIO.PUD_DOWN)
GPIO.setup(beam_middle, GPIO.IN, pull_up_down=GPIO.PUD_DOWN)
GPIO.setup(beam_right, GPIO.IN, pull_up_down=GPIO.PUD_DOWN)

try:
    # validate_beams
    for GPIO_pin, position in zip([beam_left, beam_middle, beam_right], ["left", "middle", "right"]):
        while True:
            input(f"block the {position} beam. Press Enter when done")
            if GPIO.input(GPIO_pin) == 0:
                print(f"I didn't sense the {position} beam blocked, try again...")
                print(f"3 beams I sensed are: {GPIO.input(beam_left)}, {GPIO.input(beam_middle)}, {GPIO.input(beam_right)}")
                continue
            else:
                print(f"The {position} beam broken, good!!!")
                break
except KeyboardInterrupt:
    GPIO.cleanup()
    print("GPIO cleanup done.")
    exit(1)
print("Beam validation completed successfully.")

i2c_bus = SMBus()
i2c_bus.open(1)

wait_count = 0
print(f"waiting for the start signal at pin {start_pin}")

try:
    while True:
        time.sleep(1)
        start_status = GPIO.input(start_pin)
        wait_count += 1
        if wait_count < 30 and (wait_count%5==0):
            print(f"waiting, start_pin status: {start_status}, light_pin status: {GPIO.input(light_pin)}, sync_pin status: {GPIO.input(sync_pin)}")
        if start_status == 1:
            wait_count = 0
            local_time = time.localtime(time.time())
            now = get_str_now()
            print(f"recording started at {now}")
            out_file = f"{device}_startAt_{now}_digital.csv"
            record_digital(out_file)
            upload_file(out_file, f"{upload_root}/touch_digital/.")
            print(f"Ended at {get_str_now()}")
except KeyboardInterrupt:
    GPIO.cleanup()
    print("GPIO cleanup done.")
    i2c_bus.close()
    out_csv.close()

