import RPi.GPIO as GPIO

GPIO.setmode(GPIO.BCM)

light_pin = 10
GPIO.setup(light_pin, GPIO.OUT)
GPIO.output(light_pin, 1)

