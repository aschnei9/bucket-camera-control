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

pulse_lengths = [1, 1.5, 2, 2.5, 3, 3.5, 4] # Choose a random value from the list
pulse_len = 10 # 10 second each pulse
cycle_len = 900 # 15 minutes start a new video

led_pin = machine.Pin(25, machine.Pin.OUT)
start_pin = machine.Pin(14, machine.Pin.OUT)
sync_pin = machine.Pin(15, machine.Pin.OUT)
light_dark_pin = machine.Pin(3, machine.Pin.OUT)
photoresistor = machine.ADC(26)

def update_light(bright_threhold):
    if photoresistor.read_u16() > bright_threhold: # if photoresistor.read_u16() < bright_threhold:
        light_dark_pin.value(0)
    else:
        light_dark_pin.value(1)

def pulse(pin1, duration):
    led_pin.value(1)
    pin1.value(1)
    utime.sleep(duration)
    pin1.value(0)
    led_pin.value(0)

start_time = utime.time()
start_signal_len = 3
next_pusle_len = pulse_lengths[0]
next_pulse = start_time + start_signal_len
next_cycle = start_time

while True:
    cur_time = utime.time()
    if cur_time > next_cycle:
        pulse(start_pin, start_signal_len)
        next_cycle = next_cycle + cycle_len + 10 # 10s breath rooms between intervals
    elif cur_time > next_pulse:
        pulse(sync_pin, next_pusle_len)
        update_light(bright_threhold = 23000) # 35000
        next_pulse += pulse_len
    else:
        next_pusle_len = random.choice(pulse_lengths)

while True:
    pulse(start_pin, 5)
    update_light(bright_threhold = 23000)
    for i in range(180): # for 1800s each recording
        update_light(bright_threhold = 23000)
        this_pulse = random.choice(pulse_lengths)
        pulse(sync_pin, this_pulse)
        utime.sleep(pulse_len - this_pulse)
    utime.sleep(5)
