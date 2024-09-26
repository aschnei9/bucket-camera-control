import csv
from glob import glob
files = glob("*video_timestamps/*_2024-09-26*.csv")
files.sort()

good_vid, bad_vid = [], []

for file_path in files:
    timestamps = []
    with open(file_path, 'r') as file:
        reader = csv.reader(file)
        try:
            next(reader)
        except:
            continue
        for row in reader:
            timestamps.append(float(row[0]))  # Convert the first element to a float
    differences = [round((timestamps[i+1] - timestamps[i]) * 1000, 2) for i in range(len(timestamps) - 1)]
    max_diff = max(differences)
    max_diff_idx = differences.index(max_diff)
    # if max_diff > 60:
    print(file_path)
    print(max_diff, max_diff_idx)
    # print(differences[max_diff_idx - 3 : max_diff_idx + 10])
    # print("---")
    #     bad_vid.append((file_path, max_diff, max_diff_idx))
    # else:
    #     good_vid.append((file_path, max_diff, max_diff_idx))

# print(f"there are {len(good_vid)} good videos, and {len(bad_vid)} bad_vids")
