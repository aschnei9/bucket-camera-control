import glob
import csv
from collections import Counter
from cross_clustering_utils import *
root = "/hlabhome/jimmy.zhong/als_ladder/cross_analysis"

ve = "vertical exploration"
ss = "stall and sniff"
sub_category = ["mix", "uturn", ve, ss, "stretch", "bound", "trot", "walk"] # "gallop", 
big_category = ["mix", "uturn", ve, ss, "stretch", "purposeful"]
tmp_big = [x for x in big_category if x != 'mix'] 
tmp_sub = [x for x in sub_category if x != 'mix']

numeric_map_category = {key:i for i, key in enumerate(tmp_big)}
numeric_map_subtype = {key:i for i, key in enumerate(tmp_sub)}
flip_map_category = {v: k for k, v in numeric_map_category.items()}
flip_map_subtype = {v: k for k, v in numeric_map_subtype.items()}

feature_list = ["max_touch_time", "touch_mean", "touch_covariance", "last_duration", "last_touch_prop", # "reg_mse", 
                "num_of_touches", "num_of_rung_touch", "num_of_rung_matched", 'touch_density', # 'rung_touch_ratio',
                "bound_score", "prop2_over_prop3", "min_AHLP", "max_AFLP",
                "last_touch_prop", "last_duration", "is_uturn",
                "2_touch_time", "3_touch_time", "4_touch_time", # "1_touch_time", 
                "2_touch_prop", "3_touch_prop", "4_touch_prop", # "1_touch_prop", 
                "consistent_two_touch_ms", # params from long 2-rung touch, "consistent_two_touch_prop", 
                "rung_match_time", "rung_match_prop", "onladder_duration", "speed_mean", "speed_std", "speed_consistency", "speed_below_quarter"]

non_feature = ["animal", "rungTouch_obj_start", "cross_start"] # "left_side_offset", "right_side_offset" left out

def read_all_labels(animals, verbose = 1, end_key_word = "", include_uturn=False):
    if include_uturn:
        sub_category.append("uturn")
        big_category.append("uturn")
    category_dict = {}
    subtype_dict = {}
    for a in animals:
        manual_labels = glob.glob(f"{root}/manual_labelled_crosses/categorization_{a}*{end_key_word}.csv")
        for f in manual_labels:
            with open(f, mode='r') as file:
                reader = csv.DictReader(file)
                for r in reader:
                    cross_key = f"{r['cross_obj']}_{r['cross_start']}"
                    cat = r['manual_category'].strip()
                    sub = r['subtypes'].strip()
                    if sub in ["duck under", "rearing", ve]:
                        subtype_dict[cross_key] = ve
                        category_dict[cross_key] = ve
                    elif sub in ["sniff under", "stop", ss] or cat == "stop":
                        subtype_dict[cross_key] = ss
                        category_dict[cross_key] = ss
                    elif sub in ["walk", "trot", "bound"]:
                        subtype_dict[cross_key] = sub
                        category_dict[cross_key] = "purposeful"
                    elif include_uturn and (sub == "uturn"):
                        subtype_dict[cross_key] = "uturn"
                        category_dict[cross_key] = "uturn"
                    elif cat == "mix":
                        subtype_dict[cross_key] = cat
                        category_dict[cross_key] = cat                  
                    elif sub == "stretch":
                        subtype_dict[cross_key] = sub
                        category_dict[cross_key] = sub
                    else:
                        if cat and cat != "None" and cat != "NaN" and verbose:
                            print("skipping this cross label because its label is weird: ", cat, sub)
                            continue
    print(f"I read in {len(category_dict)} crosses with big category, and {len(subtype_dict)} crosses with small category")
    return category_dict, subtype_dict

def too_far_apart(touch1, touch2, dist = 2):
    return abs(touch2["rungNum"] - touch1["rungNum"]) > dist

def flatten(list_of_lists):
    return [item for sublist in list_of_lists for item in sublist]

def get_gait_touch(cd, min_duration = 60):
    touch_list = []
    for side in ["A", "B"]:
        for rungNum, rungTouch in enumerate(cd[f"unmixed_touch_0x5{side}"]):
            for touch in rungTouch:
                touch_dict = {
                    "start" : touch[0],
                    "end" : touch[1],
                    "duration" : touch[1] - touch[0],
                    "side" : side,
                    "rungNum" : rungNum
                }
                if touch_dict["duration"] >= min_duration:
                    touch_list.append(touch_dict)
    touch_list = sorted(touch_list, key=lambda x: x['start'])
    # touch_list = touch_annealing(touch_list)
    return touch_list

def start_within_tolerance(cur_touch, nxt_touch, phase, tolerance):
    dur = (cur_touch["duration"] + nxt_touch["duration"]) /2
    early_bound = round(cur_touch["end"] - tolerance * dur)
    late_bound = round(cur_touch["end"] + tolerance * dur)
    # print(early_bound, late_bound, nxt_touch["start"])
    return bool(early_bound <= nxt_touch["start"] <= late_bound)

def is_bound(cd):
    GT = get_gait_touch(cd)
    bound_score = 0
    i = 0
    while i < len(GT) - 1:
        if len(GT) - 2 == i:
            bound_score += bound_helper(GT[i], GT[i + 1], False, False)
        elif len(GT) - 3 == i:
            bound_score += bound_helper(GT[i], GT[i + 1], GT[i + 2], False)
        else:
            bound_score += bound_helper(GT[i], GT[i + 1], GT[i + 2], GT[i + 3])
        i += 1
    return bound_score

def bound_helper(t1, t2, t3, t4, start_synchrony_thsd=0.15, end_synchrony_thsd = 0.15, max_rung_dist=0, verbose = 0):
    """
    Detect bound gait pattern with enhanced constraints
    
    Parameters:
    - t1, t2: Touch dictionaries to compare
    - synchrony_threshold: Maximum time difference for touch starts (ms)
    - end_synchrony_threshold: Maximum time difference for touch ends (ms)
    - max_rung_dist: Maximum acceptable distance between rungs
    - duration similarity
    
    Returns:
    - Boolean indicating if touches form a bound pattern
    """
    long_duration = max(t1["duration"], t2["duration"])
    short_duration = min(t1["duration"], t2["duration"])
    start_diff = abs(t2['start'] - t1['start'])
    end_diff = abs(t2['end'] - t1['end'])
    sync_thsd = min(long_duration * 0.15, 35)
    if long_duration < 150: # front + back paw landing takes a while
        if verbose: print("touch duration too short failed")
        return 0
    elif too_far_apart(t1, t2, dist=max_rung_dist):
        if verbose: print("rung proximity failed")
        return 0
    elif start_diff > sync_thsd:
        if verbose: print("start synchrony failed")
        return 0
    elif end_diff > sync_thsd:
        if verbose: print("end synchrony failed")
        return 0
    elif short_duration / long_duration < 0.75: # duration similarity
        if verbose: print("duration similarity failed")
        return 0
    else:
        return 1

def find_alternating_touch(gait_touch, cur_idx):
    alternating_touch = [gait_touch[cur_idx]]
    for touch in gait_touch[cur_idx + 1:]:
        cur_side = alternating_touch[-1]["side"]
        cur_rung = alternating_touch[-1]["rungNum"]
        rung_dif = touch["rungNum"] - cur_rung
        if cur_side != touch["side"] and (3 >= rung_dif >= 0):
            alternating_touch.append(touch)
    return alternating_touch

def get_alternating_hindpaw_leave_phase(s1_touch1, s2_touch1, s1_touch2, s2_touch2,
                                        verbose = False, rung_normalization = 0): # 0.03
    """
    Computes the relative timing of when the alternating hindpaw leaves the ground within a gait cycle.

    A complete gait cycle is defined from the start of `s2_touch1` to the start of `s2_touch2`.
    Within this cycle, the end time of `s1_touch1` marks the moment when the alternating hindpaw 
    (on the opposite side) lifts off the ground. This function returns the proportion of the gait cycle 
    that has passed at the moment of lift-off.

    Parameters:
    - s1_touch1, s2_touch1, s1_touch2, s2_touch2: are all dicts
    - touch data for side 1 (e.g., left) / side 2 (e.g., right) during first and step touch

    Returns:
    - float: proportion (0–1) of the gait cycle at which the hindpaw on side 1 lifts off
    - -1: if the gait cycle is malformed (e.g., due to reversed timing or overlap)

    Example:
        If the gait cycle lasts 200 ms, and the alternating hindpaw leaves at 90 ms into the cycle,
        the function returns 0.45.
    """
    if verbose:
        print("feeding in: ")
        for x in [s1_touch1, s2_touch1, s1_touch2, s2_touch2]:
            print(x)
    cycle_length = s2_touch2["start"] - s2_touch1["start"]
    
    if cycle_length <= 0:
        if verbose: print("Invalid cycle")
        return -1
    if abs(s2_touch2["rungNum"] - s1_touch1["rungNum"]) > 7:
        if verbose: print("mouse stretch too long, unlikely")
        return -1

    # Time from start of cycle to lift-off of s1 hindpaw
    time_to_liftoff = s1_touch1["end"] - s2_touch1["start"]
    normalize_in_air = (s2_touch2["rungNum"] - s2_touch1["rungNum"]) * rung_normalization
    leave_phase_prop = round(time_to_liftoff / cycle_length + normalize_in_air, 3)
    if leave_phase_prop < 0.4 or leave_phase_prop > 1.1: # almost impossible for a gait, something is going wrong
        return -1
    return leave_phase_prop

def get_alternating_frontpaw_land_phase(s1_touch1, s2_touch1, s1_touch2, s2_touch2,
                                        verbose = False, rung_normalization = 0): # 0.03
    """
    Computes the relative timing of when the alternating frontpaw lands within a gait cycle.
    """
    if verbose:
        print("feeding in: ")
        for x in [s1_touch1, s2_touch1, s1_touch2, s2_touch2]:
            print(x)
    cycle_length = s1_touch2["end"] - s1_touch1["end"]
    if cycle_length <= 0:
        if verbose: print("Invalid cycle")
        return -1
    if abs(s2_touch2["rungNum"] - s1_touch1["rungNum"]) > 7:
        if verbose: print("mouse stretch too long, unlikely")
        return -1
    time_to_liftoff = s2_touch2["start"] - s1_touch1["end"]
    normalize_in_air = (s2_touch2["rungNum"] - s2_touch1["rungNum"]) * rung_normalization
    leave_phase_prop = round(time_to_liftoff / cycle_length + normalize_in_air, 3)
    return leave_phase_prop

def get_alternating_limp_phase(cd, verbose = False):
    GT = get_gait_touch(cd)
    median_duration = np.median([x["duration"] for x in GT])
    min_duration = median_duration * 0.5
    # remove touches that are completely covered by other touchs
    filtered_GT = []
    for i, touch in enumerate(GT):
        covered = False
        for j, other in enumerate(GT):
            if i == j:
                continue
            # Check: same rung, opposite side, and the current touch is fully inside the other
            if (touch['rungNum'] == other['rungNum'] and 
                touch['side'] != other['side'] and 
                touch['start'] >= other['start'] and 
                touch['end'] <= other['end']):
                covered = True
                break
        if not covered and (touch['duration'] > min_duration):
            filtered_GT.append(touch)
    filtered_GT.sort(key=lambda x: x["start"])
    if verbose:
        print(filtered_GT)
    AHLP_list = [] # alternating hindpaw leaves
    AFLP_list = [] # alternating frontpaw lands
    if len(filtered_GT) < 4:
        return AHLP_list, AFLP_list
    for i in range(len(filtered_GT) - 3):
        AT = find_alternating_touch(filtered_GT, i)
        if len(AT) > 3:
            AHLP = get_alternating_hindpaw_leave_phase(AT[0], AT[1], AT[2], AT[3], verbose = verbose)
            AFLP = get_alternating_frontpaw_land_phase(AT[0], AT[1], AT[2], AT[3], verbose = False)
            if AHLP > 0:
                AHLP_list.append(AHLP)
            if AFLP > 0:
                AFLP_list.append(AFLP)
    return AHLP_list, AFLP_list

from scipy.stats import gaussian_kde

def plot_spectrum(df, category, colname, title = "Behavioral Spectrum"):
    fig = px.line(title=title, width=800, height=300)
    # Normalize the KDE for each behavior to have similar peak heights
    x_values = np.linspace(df[colname].min(), df[colname].max(), 1000)
    for behavior in df[category].unique():
        subset = df[df[category] == behavior]
        kde = gaussian_kde(subset[colname])  # Compute KDE for the current behavior
        y_values = kde(x_values)
        y_values_normalized = y_values / y_values.max()
        fig.add_scatter(
            x=x_values, 
            y=y_values_normalized, 
            mode="lines",
            fill='tozeroy',
            name=behavior,  # Label for the legend
            line=dict(width=2)  # Thicker lines for better visibility
        )
    fig.update_layout(
        xaxis_title=colname,
        yaxis_title="Normalized Density",
        legend_title=category
    )
    fig.show()

def get_full_state(rungs_touches, sample_point, state_window, num_rungs=10):
    # full state across all rungs
    full_state = np.zeros(num_rungs + state_window, dtype=np.uint8) # extra padder at the end to ensure no error next step
    for rung_num, rung_touches in enumerate(rungs_touches):
        for start, end in rung_touches:
            if end - start < 80:
                continue # not a substantial touch
            if start <= sample_point <= end:
                full_state[rung_num] = 1
                break  # no need to check more touches on same rung
    return full_state

def get_cd_state_history(cd, sample_interval = 50, state_window = 4, num_rungs = 10):
    cd_state_history = []
    window_start = 0
    for sample_point in range(cd["cross_start"], cd["cross_end"], sample_interval):
        # extend it to ensure we don't move out of range when it ends
        l_full_state = get_full_state(cd["unmixed_touch_0x5A"], sample_point, state_window)
        r_full_state = get_full_state(cd["unmixed_touch_0x5B"], sample_point, state_window)
        ladder_state = np.vstack((l_full_state, r_full_state))
        if np.sum(ladder_state) < 2:
            continue
        for w in range(num_rungs): # w is the most lagged behind paw
            if l_full_state[w] > 0 or r_full_state[w] > 0:
                window_start = w
                break
        # print(w, ladder_state)
        window_state = ladder_state[:,window_start:window_start+state_window]
        flattened_str = "".join(str(x) for x in window_state.flatten())
        cd_state_history.append(flattened_str)
    return cd_state_history

from itertools import groupby

def get_transition_matrix(state_hist, ignore_self_transition = False, verbose = False):
    if ignore_self_transition:
        state_hist = [key for key, _ in groupby(state_hist)]
    
    # Step 1: Unique states → index
    unique_states = list(set(state_hist))
    if verbose:
        print(f"I got {len(unique_states)} unique_states")
    state_to_idx = {s: i for i, s in enumerate(unique_states)}
    idx_to_state = {i: s for s, i in state_to_idx.items()}
    
    n_states = len(unique_states)
    
    # Step 2: Transition count matrix
    counts = np.zeros((n_states, n_states), dtype=int)
    
    for i in range(len(state_hist) - 1):
        cur_idx = state_to_idx[state_hist[i]]
        next_idx = state_to_idx[state_hist[i+1]]
        counts[cur_idx, next_idx] += 1
    
    # Step 3: Normalize → probability matrix
    with np.errstate(divide='ignore', invalid='ignore'):
        probs = np.round(counts / counts.sum(axis=1, keepdims=True), 3)
        probs[np.isnan(probs)] = 0  # replace NaN rows (no outgoing transitions)
    probs_df = pd.DataFrame(probs, index=unique_states, columns=unique_states)
    counts_df = pd.DataFrame(counts, index=unique_states, columns=unique_states)
    return counts_df, probs_df

def get_readible_rung(state_str, state_window = 5):
    active_or_not = ""
    for i, val in enumerate(state_str):
        if i == state_window:
            active_or_not += "\n"
        active_or_not += "-" if val == '0' else "o"
    return active_or_not