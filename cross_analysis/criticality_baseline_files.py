roach_hunters = ["RCC00036", "RCC00040", "RCC00042", "RCC00043", "RCC00052", "RCC00059", "RCC00083"]
non_hunters   = ["RCC00041", "RCC00045", "RCC00053", "RCC00058"]

restart_hours = [f"{i*4}_{(i+1)*4}" for i in range(30)] # [['0_4', '4_8', '8_12' ... '104_108', '108_112']

'''
Jimmy manually selecting good blocks to sort from. 
Blocks with a lot of cut off, or noisy blocks that are not yet cleaned are removed.
'''
baseline_blocks = {
    "RCC00036": {
        "RCC00036_L1_W2_2025-05-10_12-42-26": restart_hours[:5],
        "RCC00036_L1_W2_2025-05-11_08-03-17": restart_hours[:2],
        "RCC00036_L1_W2_2025-05-11_14-48-09": restart_hours[:11], # last 3 needs to be cleaned
    },
    "RCC00040": {
        "RCC00040_L5_W2_2025-05-10_12-42-11": restart_hours[:3],
        "RCC00040_L5_W2_2025-05-11_14-47-54": restart_hours[:6],
    },
    "RCC00041": {
        # restart RCC00041_L1_W2_2025-05-10_12-42-42 all bad
        "RCC00041_L1_W2_2025-05-11_08-03-33": ['0_4'],
        "RCC00041_L1_W2_2025-05-11_14-48-24": ['0_4', '4_8', '16_20', '20_24', '24_28', '28_32', '32_36', '40_44'],
    },
    "RCC00042": {
        "RCC00042_L5_W2_2025-05-27_17-19-41": restart_hours[:5]
    },
    "RCC00043": {
        "RCC00043_L1_W2_2025-05-27_17-19-57": ['16_20', '20_24'], # need to check 12_16
    },
    "RCC00045": {
        "RCC00045_L5_W2_2025-06-10_16-03-39": restart_hours[:6],
    },
    "RCC00052": {
        # restart RCC00052_L1_W2_2025-07-18_10-57-10 all bad
        "RCC00052_L1_W2_2025-07-18_13-07-26": restart_hours[:7],
    },
    "RCC00053": {
        "RCC00053_L5_W2_2025-07-18_13-07-41": ['12_16', '16_20', '20_24', '24_28']
    },
    "RCC00058": {
        "RCC00058_L5_W2_2025-09-08_15-07-28": ['0_4', '12_16', '16_20', '20_24', '40_44', '44_48']
    },
    "RCC00059": {
        "RCC00059_L5_W2_2025-09-16_11-24-34": restart_hours[2:13],
    },
    "RCC00083": {
        "RCC00083_L5_W2_2025-11-12_14-41-13": restart_hours[:13]
    }
}

pre_ladder_blocks = {
    "RCC00040": {
        "RCC00040_L5_W2_2025-05-16_14-48-58_thsd_5": ["64_68"] # ~3.5 hr
    },
    "RCC00041": {
        "RCC00041_L1_W2_2025-05-11_14-48-24_thsd_5": ["40_44", "32_36"] # 40_44 is ~2.5 hr, 36_40 is all noisy
    },
    "RCC00042": {
        "RCC00042_L5_W2_2025-05-31_15-15-58_thsd_5": ["64_68", "60_64"] # 64_68 is ~1.8 hr
    },
    "RCC00043": {
        "RCC00043_L1_W2_2025-05-27_17-19-57_thsd_4.5": ["16_20"] # the last file was 36_40, but the sorting quality is really bad
    },
    "RCC00045": {
        "RCC00045_L5_W2_2025-06-13_14-25-30_thsd_5": ["88_92"] # ~3.5 hr
    },
    "RCC00052": {
        "RCC00052_L1_W2_2025-07-18_13-07-26_thsd_5": ["24_28"] # ~4 hr
    },
    "RCC00058": {
        "RCC00058_L5_W2_2025-09-14_09-13-03_thsd_5": ["48_52", "44_48"] # 48_52 is < 1hr,
    },
    "RCC00059": {
        "RCC00059_L5_W2_2025-09-22_08-54-35_thsd_5": ["0_4"] # mouse was separated from the ladder till 13:20 ish, mouse enters the ladder at 25 minute ish of "4_8"
        # wrong: this happened long time before the ladder: "RCC00059_L5_W2_2025-09-22_08-54-35_thsd_5": ["28_32", "24_28"] # ~3.3 hr, mice was hunting at 24_28
    },
    "RCC00083" : {
        "RCC00083_L5_W2_2025-11-17_14-51-46_thsd_5": ["64_68", "60_64"] # 64_68 has < 20 minutes
    }
}

# pre_hunt_blocks = {
    
# }
