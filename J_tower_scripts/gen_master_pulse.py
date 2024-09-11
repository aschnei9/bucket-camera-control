import random

num_days = 50
pulse_interval = 10 # give a pulse every 10 seconds 
num_pulses = int(num_days * 24 * 60 * 60 / pulse_interval)

random.seed(42)

pulse_lens = []

for i in range(num_pulses):
    pulse_lens.append(random.randint(2, 10)/2)

pulse_lens_str = ' '.join(map(str, pulse_lens))

with open("ground_truth_pulse_lens.txt", "w") as file:
    file.write(pulse_lens_str)

