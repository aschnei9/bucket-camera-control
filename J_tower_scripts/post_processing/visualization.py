import np
import matplotlib.pyplot as plt
from datetime import datetime, timedelta

num_channels = 64
fs = 25000
colors = ['blue', 'green', 'red', 'cyan', 'magenta', 'yellow', 'black', 'purple', 'orange', 'brown']
factors = np.array([1.5 * 0.95 ** i for i in range(0, 10)])[:, np.newaxis]

def ranges_to_filled_arr(touches, s, e):
    filled_arr = np.zeros((len(touches), e - s), dtype=float)
    for sublist, range_list in zip(filled_arr, touches):
        for start, end in range_list:
            sublist[max(start-s, 0):min(end+1-s, e-s)] = [1] * (min(end+1-s, e-s) - max(start-s, 0))
    return filled_arr

def create_rung_touch_fig(cd, save_img_loc):
    s, e = cd["cross_start"], cd["cross_end"]
    A_recovered = ranges_to_filled_arr(cd['touch_interval_0x5A'], s, e)
    B_recovered = ranges_to_filled_arr(cd['touch_interval_0x5B'], s, e)
    fig, axs = plt.subplots(2, 1, figsize=(9, 6))
    for i, (row, color) in enumerate(zip(A_recovered, colors)):
        axs[0].plot(np.multiply(row, factors[i]), label=f'Rung {i}', color=color)
    axs[0].set_ylabel("touch?")
    axs[0].set_title(cd['direction'])
    for i, (row, color) in enumerate(zip(B_recovered, colors)):
        axs[1].plot(np.multiply(row, factors[i]), label=f'Rung {i}', color=color)
    axs[1].set_xlabel('Ladder (1000Hz)')
    axs[1].set_ylabel("touch?")
    axs[1].legend(title='left->right, 0->9')
    fig.show()
    plt.savefig(save_img_loc)


## individual crosses checking
import pickle
from glob import glob
rungTouch_obj_file = glob('/media/bs006r/RCC00020/rungTouch_objs/rungTouch_RCC00020_2024-09-27_14-17*.pkl')[0]
with open(rungTouch_obj_file, 'rb') as f:
    rungTouch_obj = pickle.load(f)

def print_cross(cd):
    print(f'cross start, end, duration: {cd["cross_start"]}, {cd["cross_end"]}, {cd["cross_duration"]}')
    print(f'outside touches {cd["touch_interval_0x5A"]}')
    print(f'inside touches {cd["touch_interval_0x5B"]}')

for i in range(min(5, len(rungTouch_obj['valid_crosses']))):
    print_cross(rungTouch_obj['valid_crosses'][i])
    print("---")

animal = "RCC00022"
file_base = "/media/bs006r"
rungTouch_file = f'{file_base}/{animal}/touch_digital/{animal}-ladder_startAt_2024-09-18_03-09-29_digital.csv'