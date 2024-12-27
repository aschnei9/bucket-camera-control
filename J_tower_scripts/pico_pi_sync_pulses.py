'''
This script is for running on pico pi.
Should be in a file called main.py
Not designed to be run on a computer with an OS
'''

'''
This script is for running on pico pi.
Should be in a file called main.py
Not designed to be run on a computer with an OS
'''

from machine import Pin, PWM
import utime
import random

random.seed(42)
pulse_len = 10 # 10 second each pulse
# cycle_len = 900 # 15 minutes start a new video

led_pin = machine.Pin(25, machine.Pin.OUT)
# start_pin = machine.Pin(14, machine.Pin.OUT)
sync_pin = machine.Pin(15, machine.Pin.OUT)
light_dark_pin = machine.Pin(3, machine.Pin.OUT)
photoresistor = machine.ADC(26)

def update_light(bright_threhold):
    if photoresistor.read_u16() < bright_threhold: # if photoresistor.read_u16() > bright_threhold:
        light_dark_pin.value(0)
    else:
        light_dark_pin.value(1)

def pulse(pin1, duration):
    led_pin.value(1)
    pin1.value(1)
    utime.sleep(duration)
    pin1.value(0)
    led_pin.value(0)

# for frame triggering
framerate = 60
shutter = 6000 # In microseconds
frame_length = 1000000 / framerate

for pin_num in [16, 17]:
    frame_trigger_pin = PWM(Pin(pin_num))
    frame_trigger_pin.freq(framerate)
    frame_trigger_pin.duty_u16(int((1 - (shutter - 14) / frame_length) * 65535))

start_time = utime.time()
next_pulse = start_time

while True:
    now = utime.time()
    if now >= next_pulse:
        pusle_duration = random.randint(2, 10)/2
        pulse(sync_pin, pusle_duration)
        # cage 5 (in the shaded recording room): 2000
        update_light(bright_threhold = 2000) # 40000
        next_pulse += pulse_len
    else:
        utime.sleep(next_pulse - now)



