from smbus2 import SMBus
import time
import RPi.GPIO as GPIO
import csv
import sys
from datetime import datetime
from auto_utils import validate_rungs, get_hostname, read_touch_status, get_str_now, upload_file, reset_mpr121, write_log, create_dir

sample_freq = 1000 # Hz
step_time = 1/sample_freq
out_csv = None

beam_left, beam_middle, beam_right = 7, 8, 9 # facing 0x5A
light_pin = 10
sync_pin = 19
if "cage5" in get_hostname():
    sync_pin = 21 # cage5 pin 19 is broken
    beam_middle = 25
start_pin = 20

face_addr, face_bus = 0x5B, 1
back_addr, back_bus = 0x5A, 1 # 2 if there are 2 physical SDA/SCL cables coming into raspberry pi (used in ephys recording cages)

try:
    if len(sys.argv) < 3:
        raise ValueError("Please provide upload_location and animal_name.")
    upload_loc = sys.argv[1].strip()
    animal_name = sys.argv[2].strip()
    validating = True if (len(sys.argv) < 4 or sys.argv[3] != "skip") else False  # type "skip" to skip rung touch validation
    upload_root = f"{upload_loc}/{animal_name}"
    upload_loc = f"{upload_root}/touch_digital"
    log_file = f"log_{animal_name}_{get_str_now()}.txt"
    create_dir(upload_loc)
    print(f"I will upload my csv to {upload_loc}")
except ValueError as e:
    print(f"Error: {e}")
    sys.exit(1)

try:
    reset_mpr121(face_addr, face_bus)
except OSError as e:
    print(f"ERROR !!!!!! \n Ladder {str(face_addr)}, bus {face_bus} (face) not connected: {e}")
    sys.exit(1)

try:
    reset_mpr121(back_addr, back_bus)
except OSError as e:
    print(f"ERROR !!!!!! \n Ladder {str(back_addr)}, bus {back_bus} (back) not connected: {e}")
    sys.exit(1)

if validating:
    validate_rungs(face_addr, "B", face_bus)
    validate_rungs(back_addr, "A", back_bus)
print(f"MPR121 reset to desired settings. {read_touch_status(face_addr, face_bus)}, {read_touch_status(back_addr, back_bus)}")

'''
The columns for the output csv is:
0. timestamp -> wall time
1. state machine (1,2,3)
2. 0x5a
3. 0x5b
4. pico pi sync pulse
'''
def record_digital(out_file,
                   sampling_duration = 1800, # seconds, 30 minutes
                   cur_light_state = -1 # 0 off, 1 on
                   ): 
    global out_csv
    cur_row = [0] * 6
    too_slow, too_quick, nrow = 0, 0, 0
    with open(out_file, 'w', newline = "\n") as out_csv: # buffering=1 => automatically flush the file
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
                try:
                    cur_row[3] = i2c_back.read_word_data(back_addr, 0x00)
                    cur_row[4] = i2c_face.read_word_data(face_addr, 0x00)
                except OSError as e:
                    print(f"I2C communication error: {e}")
                    cur_row[3] = -1
                    cur_row[4] = -1
                    too_slow += 1
            cur_row[1] = GPIO.input(sync_pin)
            cur_row[2] = (GPIO.input(beam_left) << 2) | (GPIO.input(beam_middle) << 1) | (GPIO.input(beam_right))
            
            # cur_row[5] = GPIO.input(light_pin)
            hour = datetime.fromtimestamp(begintime).hour
            light_state = 1 if 7 <= hour < 19 else 0
            # second = datetime.fromtimestamp(begintime).second
            # light_state = 1 if second % 2 == 0 else 0
            if cur_light_state != light_state:
                cur_light_state = light_state
                GPIO.output(light_pin, light_state)
            cur_row[5] = light_state
            
            writer.writerow(cur_row)
            nrow += 1
            begintime += step_time
            deadline += step_time
    return too_slow, nrow

try:
    GPIO.setmode(GPIO.BCM)
    GPIO.setup(sync_pin, GPIO.IN, pull_up_down=GPIO.PUD_UP)
    # GPIO.setup(light_pin, GPIO.IN)
    GPIO.setup(light_pin, GPIO.OUT)
    GPIO.setup(start_pin, GPIO.IN)
    GPIO.setup(beam_left, GPIO.IN, pull_up_down=GPIO.PUD_DOWN)
    GPIO.setup(beam_middle, GPIO.IN, pull_up_down=GPIO.PUD_DOWN)
    GPIO.setup(beam_right, GPIO.IN, pull_up_down=GPIO.PUD_DOWN)
except ValueError as e:
    print("Did you reinstall the new (not old) rpi-lgpio package?")
    print("Or did you clean up the last GPIO pin session?")
    print(f"Error: {e}")
    sys.exit(1)

if validating:
    try: # validate_beams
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

try:
    i2c_face = SMBus()
    i2c_face.open(face_bus)
    i2c_back = SMBus()
    i2c_back.open(back_bus)
except ValueError as e:
    print("Failed to open i2c communcation, did you do")
    print('1. sudo raspi-config => navigate to "Interfacing Options". Select I2C and enable it.')
    print('2. sudo nano /boot/firmware/config.txt => jack up the clock rate to 400kHz, using "dtparam=i2c_arm=on,i2c_arm_baudrate=400000" ???')
    print(f"Error: {e}")
    sys.exit(1)

try:
    while True:
        out_file = f"{animal_name}-ladder_startAt_{get_str_now()}_digital.csv"
        write_log(log_file, f"writing to {out_file}, light_pin: {GPIO.input(light_pin)}, sync_pin: {GPIO.input(sync_pin)} \n")
        too_slow, nrow = record_digital(out_file)
        upload_file(out_file, log_file, upload_loc)
        write_log(log_file, f"Ended at {get_str_now()}, missed {too_slow} samples, wrote {nrow} lines \n")
except KeyboardInterrupt:
    GPIO.cleanup()
    print("GPIO cleanup done.")
    i2c_face.close()
    i2c_back.close()
    out_csv.close()


