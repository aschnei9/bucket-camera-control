import re
import os
import pandas as pd
import numpy as np
import pickle
from typing import Dict, List, Optional, Union, Any, Tuple
from datetime import datetime, timedelta
from criticality_baseline_files import roach_hunters, non_hunters
from criticality_baseline_files import pre_ladder_blocks
from criticality_baseline_files import baseline_blocks

#### Create a SQL-like infrastructure that allow me to filter data in a human readable way
def get_d2_below_10(df):
    return df["d2"] < 10

def get_col_below_x(df, col, x):
    return df[col] < x

def get_col_above_x(df, col, x):
    return df[col] > x

def get_col_true_false(df, col, bool_choice):
    return df[col] == bool_choice

def get_animal(df, animal):
    return df["animal"] == animal

def get_status_str(df, status_str):
    return df["status"].str.contains(status_str, na=False)

def match_col_str(df, col_str, match_str):
    return df[col_str].str.contains(match_str, na=False)

# all filter functions need to be defined in this registry
FILTER_REGISTRY = {
    "d2_below_10": get_d2_below_10,
    "animal": get_animal,
    "status_str": get_status_str,
    "match_col_str": match_col_str,
    "get_col_true_false": get_col_true_false,
    "col_below_x": get_col_below_x,
    "col_above_x": get_col_above_x,
}

def filter_df(df, filter_list):
    mask = np.ones(len(df), dtype=bool)
    for filter_name, params in filter_list:
        mask &= FILTER_REGISTRY[filter_name](df, **params)
    return df[mask]

animals = list(baseline_blocks.keys())
print(animals)

animal_meta = {}
for a in animals:
    if a in roach_hunters:
        a_status = "hunter"
    elif a in non_hunters:
        a_status = "non-hunter"
    else:
        a_status = "no hunt"
    if a in pre_ladder_blocks:
        a_status += ", ladder"
    else:
        a_status += ", no ladder"
    animal_meta[a] = a_status

animal_meta["RCC00043"] = "exclude(?)"


#### Getting a dictionary of animal performance
# 1. The first learning metric is based on cross speed percentile
# 2. The second are based on when the animal learns "trot", "walk", etc.

tmp_loc = "/media/HlabShare/jimmy_work/ladder_analysis_obj"

def first_cross_type_index(crosses: List[Dict], cross_type: str) -> int:
    for i, cross in enumerate(crosses):
        if cross.get("pred_subtype") == cross_type:
            return i
    return np.nan

def reach_cross_type_window_index(all_crosses, cross_type, window, thsd):
    end = len(all_crosses) - window
    for i in range(end):
        window_cross = all_crosses[i : i + window]
        count = sum(cd["pred_subtype"] == cross_type for cd in window_cross)
        if count >= thsd:
            return i + window // 2
    return np.nan

def first_below_thsd(values, thsd):
    for idx, val in enumerate(values):
        if val <= thsd:
            return idx, thsd
    return np.nan, thsd

def percentile_metric_learning(crosses, percentile, key):
    # use crosses in the last day as baseline
    last_day_limit = crosses[-1]["start_time"] - timedelta(hours = 48)
    
    all_values = np.array([cd.get(key, np.nan) for cd in crosses])
    baseline_values = np.array([cd.get(key, np.nan) for cd in crosses if cd["start_time"] > last_day_limit])
    
    baseline_values = baseline_values[~np.isnan(baseline_values)]
    all_values = all_values[~np.isnan(all_values)]
    
    percentile_value = np.percentile(baseline_values, percentile)
    return first_below_thsd(all_values, percentile_value)

# def percentile_metric_learning(crosses, percentile, key):
#     '''
#     Given many crosses, give the first index of the cross that have key value below a fixed percentile
#     '''
#     all_values = np.array([cd.get(key, np.nan) for cd in crosses])
#     all_values = all_values[~np.isnan(all_values)]
#     percentile_value = np.percentile(all_values, percentile)
#     return first_below_thsd(all_values, percentile_value)
    
def reach_window_index_similarity(all_crosses, key, window, thsd, threshold_value):
    '''
    Given many crosses, find the first window which have > thsd (count) crosses below a threshold_value (similiarity)
    '''
    end = len(all_crosses) - window
    for i in range(end):
        window_cross = all_crosses[i : i + window]
        count = sum(cd.get(key, np.inf) <= threshold_value for cd in window_cross)
        if count >= thsd:
            return i + window // 2
    return np.nan

def lowest_window_mean(y, num_windows=50):
    y = np.asarray(y)
    # Compute moving window sum using convolution
    window_sums = np.convolve(y, np.ones(num_windows), mode='valid')
    window_means = window_sums / num_windows
    min_mean = np.min(window_means)
    # min_index = np.argmin(window_means)
    return min_mean

def window_slider(animal_crosses, window_size=20, end=1200, allowed_types=None, verbose=1):
    step_size = window_size // 2
    animal = animal_crosses[0]["animal"]
    with open(f"{tmp_loc}/pairwise_dist_{animal}.pkl", 'rb') as file:
        dist_matrix = pickle.load(file)
    included_crosses = set(dist_matrix.index)
    animal_clean = animal.replace("Ladder", "")

    if allowed_types:
        filtered_cd_key = [ cd["key"] for cd in animal_crosses
        if (cd["pred_subtype"] in allowed_types) and (cd["key"] in included_crosses)]
    else:
        filtered_cd_key = [ cd["key"] for cd in animal_crosses
        if (cd["key"] in included_crosses)]
    out_arr = []
    for i in range(window_size, min(len(filtered_cd_key), end), step_size):
        window_key = filtered_cd_key[i-window_size:i]
        win_matrix = dist_matrix.loc[window_key, window_key]
        if verbose and win_matrix.shape != (window_size, window_size):
            continue
        out_arr.append(win_matrix)
    return out_arr

def reach_lowest_window_mean(animal_crosses, window_size, num_windows, stat_type, allowed_types=None):
    # allowed_types is cross tyeps
    window_dist_matrixes = window_slider(animal_crosses, window_size=window_size, allowed_types=allowed_types, verbose=0)
    if len(window_dist_matrixes) == 0:
        print("ERROR!!! len(window_dist_matrixes) == 0")
        return np.nan, None
    if stat_type == "mean":
        y = np.array([np.mean(t) for t in window_dist_matrixes])
    elif stat_type == "median":
        y = np.array([np.median(t) for t in window_dist_matrixes])
    else:
        raise ValueError("stat_type must be mean or median")
    thsd = lowest_window_mean(y, num_windows=num_windows)

    first_idx = np.where(y < thsd)[0]
    if len(first_idx) == 0:
        print("ERROR! Can't find the first_idx where y < thsd")
        return np.nan, window_dist_matrixes

    reach_idx = first_idx[0] + window_size
    return reach_idx, window_dist_matrixes

def dist_to_medoid(mat):
    # interpretation: tightest representative cross
    row_sums = mat.sum(axis=1)
    medoid_idx = np.argmin(row_sums)
    centrality_score = row_sums[medoid_idx]
    sum_dist = np.sum(np.sqrt(mat[medoid_idx, mat[medoid_idx] > 0]))
    return sum_dist

from scipy.sparse.csgraph import minimum_spanning_tree
def window_stat_reach_percentile(animal_crosses, window_size, percentile, stat_type, allowed_types=None):
    # allowed_types is cross tyeps
    window_dist_matrixes = window_slider(animal_crosses, window_size=window_size, allowed_types=allowed_types, verbose=0)
    upper_list = [dist_matrix.values[np.triu_indices(window_size, k=1)] for dist_matrix in window_dist_matrixes]
    
    if len(window_dist_matrixes) == 0:
        print("ERROR!!! len(window_dist_matrixes) == 0")
        return np.nan, None
    if stat_type == "mean":
        y = np.array([np.mean(t) for t in upper_list])
    elif stat_type == "median":
        y = np.array([np.median(t) for t in upper_list])
    # Actually, IQR or mst asks the flexibility of the animal. An animal can converge, but still have a big mst and IQR
    elif stat_type == "IQR":
        y = np.array([np.percentile(t, 75) - np.percentile(t, 25) for t in upper_list])
    elif stat_type == "mst":
        y = np.array([
            minimum_spanning_tree(dist_matrix.values).sum()
            for dist_matrix in window_dist_matrixes
        ], dtype=float)
    elif stat_type == "distToMedoid":
        y = np.array([dist_to_medoid(t.values) for t in window_dist_matrixes])
    elif stat_type == "mad": # Median Absolute Deviation
        y = np.array([
            np.median(np.abs(t - np.median(t)))
            for t in upper_list
        ])
    else:
        raise ValueError("stat_type must be mean or median")
    y = y[~np.isnan(y)]
    thsd = np.percentile(y, percentile)
    first_idx = np.where(y < thsd)[0]
    step_size = window_size // 2
    reach_idx = (first_idx[0] * step_size) + step_size
    return reach_idx, window_dist_matrixes

def condition_resolver(conditions_str):
    cond_pattern = re.compile(r'(?P<metric>\w+) below (?P<threshold>[\d\.]+)')
    conditions = []
    for cond in cond_pattern.finditer(conditions_str):
        conditions.append({
            "metric": cond.group("metric"),
            "threshold": float(cond.group("threshold"))
        })
    return conditions

def filter_cross_less_than_condition(a_crosses, conditions):
    filtered_crosses = []
    for cd in a_crosses:
        include = True
        for cond in conditions:
            if cd.get(cond["metric"]) > cond["threshold"]: # then skip
                include = False # skip this cross
                break
        if include:
            filtered_crosses.append(cd)
    return filtered_crosses

# fixed values from other notebooks

# from D2_preyCapture/pray_capture_last_strike.ipynb
prey_capture_performance_dict = {
    "last strike duration slope": {
        "RCC00036": 4.287, "RCC00040": 2.469, "RCC00042": 1.761, "RCC00043": 1.498, "RCC00052": 3.645, "RCC00059": 2.743,
        "RCC00083": 3.746, "RCC00094": 5.737, "RCC00095": 1.783, "RCC00098": 1.990, "RCC00100": 1.561, "RCC00103": 5.138,
        "RCC00105": 3.438, "RCC00108": 1.847,
    },
    "last strike duration learned trial num": {
        "RCC00036": 10, "RCC00040": 15, "RCC00042": 18, "RCC00043": 11, "RCC00052": 10, "RCC00059": 10,
        "RCC00083": 8,  "RCC00094": 6,  "RCC00095": 12, "RCC00098": 10, "RCC00100": 8,  "RCC00103": 7,
        "RCC00105": 10, 'RCC00108': 16,
    },
    "last strike duration exponential tau": {
        'RCC00036': 0.241, 'RCC00040': 0.136, 'RCC00042': 0.11, 'RCC00043': 0.283, 'RCC00052': 0.216, 'RCC00059': 0.235,
        'RCC00083': 0.199, 'RCC00094': 0.379, 'RCC00095': 0.219, 'RCC00098': 0.207, 'RCC00100': 0.218, 'RCC00103': 0.298,
        'RCC00105': 0.222, 'RCC00108': 0.120,
    },
    "prey capture duration slope": {
        'RCC00036': 0.079, 'RCC00040': 0.093, 'RCC00042': 0.075, 'RCC00043': 0.141, 'RCC00052': 0.344, 'RCC00059': 0.028,
        'RCC00083': 0.175, 'RCC00094': 0.624, 'RCC00095': 0.081, 'RCC00098': 0.506, 'RCC00100': 0.07, 'RCC00103': 0.322,
        "RCC00105": 0.066, 'RCC00108': 0.059,
    },
    "prey capture duration learned trial num": {
        'RCC00036': 10, 'RCC00040': 14, 'RCC00042': 15, 'RCC00043': 9, 'RCC00052': 4, 'RCC00059': 22,
        'RCC00083': 10, 'RCC00094': 4, 'RCC00095': 16, 'RCC00098': 4, 'RCC00100': 22, 'RCC00103': 6,
        "RCC00105": 18, 'RCC00108': 11,
    },
    "prey capture duration exponential tau": {
        'RCC00036': 0.103, 'RCC00040': 0.073, 'RCC00042': 0.089, 'RCC00043': 0.254, 'RCC00052': 0.5,  'RCC00059': 0.023,
        'RCC00083': 0.224, 'RCC00094': 0.401, 'RCC00095': 0.143, 'RCC00098': 0.371, 'RCC00100': 0.019,'RCC00103': 0.325,
        "RCC00105": 0.127, 'RCC00108': 0.185,
    },
    "prey capture duration exponential tau exclude failed trials": {
        'RCC00036': 0.143, 'RCC00040': 0.107, 'RCC00042': 0.165, 'RCC00043': 0.247, 'RCC00052': 0.5, 'RCC00059': 0.061,
        'RCC00083': 0.27, 'RCC00094': 0.5, 'RCC00095': 0.072, 'RCC00098': 0.236, 'RCC00100': 0.0, 'RCC00103': 0.325,
        'RCC00105': 0.042, 'RCC00108': 0.125,
    },
}

class AnimalPerformance:
    """ A class to query animal performance metrics with flexible query system."""
    def __init__(self, animals: List[str], all_crosses: Dict[str, List[Dict]]):
        """
        Initialize Parameters:
        -----------
        animals : List[str]
            List of animal IDs
        all_crosses : Dict[str, List[Dict]]
            Dictionary mapping animal IDs to their lsit of cross dictionary (cd)
        """
        self.animals = animals
        self.all_crosses = all_crosses
        # Regex patterns for query related to count / numbers
        self.patterns = {
            'window trot': re.compile(r'^reach (?P<threshold>\d+) trots in (?P<window>\d+) crosses$'),
            'window walk': re.compile(r'^reach (?P<threshold>\d+) walks in (?P<window>\d+) crosses$'),

            # cross time for learning
            'first percentile': re.compile(
                r'^first (?P<percentile>\d+)th percentile cross'
                r'(?:, (?P<conditions>.+))?$'
            ),
            'window percentile': re.compile(
                r'^reach (?P<threshold>\d+) (?P<percentile>\d+)th percentile in (?P<window>\d+) crosses'
                r'(?:, (?P<conditions>.+))?$'
            ),

            # percentile of similarity for learning
            'similarity first percentile': re.compile(
                r'^first (?P<percentile>\d+)th percentile similarity to last-(?P<last_n>\d+)'
                r'(?:, (?P<conditions>.+))?$'
            ),
            'similarity window percentile': re.compile(
                r'^reach (?P<threshold>\d+) (?P<percentile>\d+)th percentile similarity to last-(?P<last_n>\d+) in (?P<window>\d+) crosses'
                r'(?:, (?P<conditions>.+))?$'
            ),

            # absolute similarity value for learning
            'similarity first absolute': re.compile(
                r'^first below (?P<absolute_similarity>\d+) similarity to last-(?P<last_n>\d+)'
                r'(?:, (?P<conditions>.+))?$'                                       
            ),
            'similarity window absolute': re.compile(
                r'^reach (?P<threshold>\d+) below (?P<absolute_similarity>\d+) similarity to last-(?P<last_n>\d+) in (?P<window>\d+) crosses'
                r'(?:, (?P<conditions>.+))?$'
            ),

            # pairwise distance based learning
            'pairwise distance stats': re.compile(r'^(?P<stat>mean|median|sum) of first (?P<n>\d+) pairwise distance'),
            'reach lowest window mean': re.compile(
                r'^reach lowest (?P<stat>mean|median) with window (?P<window>\d+)( only (?P<types>.+))?$'
            ),
            'window stat reach percentile': re.compile(
                r'^reach (?P<percentile>\d+)th percentile window-(?P<window>\d+)\s+(?P<stat>mean|median|IQR|mst|distToMedoid|mad)(?:\s+only (?P<types>.+))?$'
            ),
        }
        rows = []
        for animal in self.animals:
            r = {"animal": animal} # r for row
            pc_keys = ["prey capture duration exponential tau exclude failed trials"]
            for pc_datatype in ["last strike", "prey capture"]: # prey capture is the full duration of the trial
                for stats_tyep in ["slope", "learned trial num", "exponential tau"]:
                    pc_keys.append(f"{pc_datatype} duration {stats_tyep}") # PC for prey capture
            
            for pc_key in pc_keys:
                pc_performance_dict = prey_capture_performance_dict[pc_key]
                r[pc_key] = pc_performance_dict.get(animal, np.nan)
            if animal in self.all_crosses: # ladder animals only
                r["first trot"] = first_cross_type_index(self.all_crosses[animal], "trot")
                r["first walk"] = first_cross_type_index(self.all_crosses[animal], "walk")
            rows.append(r)
        self.summary_df = pd.DataFrame(rows).set_index("animal")
    
    def _parse_query(self, query_str: str) -> Dict[str, Any]:
        for query_type, pattern in self.patterns.items():
            match = pattern.match(query_str)
            if match:
                return {
                    'type': query_type,
                    'params': match.groupdict(),
                    'original_query': query_str
                }
        # No match found
        return {
            'type': 'unknown',
            'params': {},
            'original_query': query_str
        }

    def add_new_metric(self, animal_performance_dict, metric_name):
        new_col = []
        for animal in self.animals:
            new_col.append(animal_performance_dict.get(animal, np.nan))
        self.summary_df[metric_name] = np.array(new_col)
        # reorganize the df, prevent warning: PerformanceWarning: DataFrame is highly fragmented
        self.summary_df = self.summary_df.copy()
        return 0

    def dist_to_last_n_key(self, last_n): # do this becasue this will be used many times
        return f"min_dist_to_last_{last_n}_crosses" # version 1
        # return f"min_dist_to_last_{last_n}_crosses_prop"
        # return f"min_dist_to_{int(last_n)}_crosses_before_1400"
    
    def _compute_metric(self, query_str: str) -> pd.Series:
        """Compute metric based on query_str."""
        parsed_query = self._parse_query(query_str)
        params, query_type, query_str = parsed_query['params'], parsed_query['type'], parsed_query['original_query']

        if query_type == 'pairwise distance stats':
            legal_stats = set(['mean', 'median', 'sum'])
            stats_type, num_crosses = str(params['stat']), int(params['n'])
            if stats_type not in legal_stats:
                print(f"Unknown pairwise distance stats: {query_str}. The first word can only be {legal_stats}.")
                return 33

            pair_dist_stats = []
            for animal in self.animals:
                stat = np.nan # safe-case for non-ladder animals
                if animal in self.all_crosses:
                    pairwise_dict_f = f"{tmp_loc}/pairwise_dist_{animal}Ladder.pkl"
                    if not os.path.exists(pairwise_dict_f):
                        pairwise_dict_f = f"{tmp_loc}/pairwise_dist_{animal}.pkl"
                    with open(pairwise_dict_f, 'rb') as file:
                        dist_matrix = pickle.load(file)
                    dist_matrix = dist_matrix.iloc[0:num_crosses, 0:num_crosses]
                    if stats_type == "sum":
                        stat = dist_matrix.values.sum() / 2
                    elif stats_type == "median":
                        stat = np.median(dist_matrix.values)
                    elif stats_type == "mean":
                        stat = dist_matrix.values.mean()
                pair_dist_stats.append(stat)
            self.summary_df[query_str] = pair_dist_stats
            return 0
        
        # reach 2 trot in 10 crosses
        elif query_type == 'window trot' or query_type == 'window walk':
            cross_type = query_type.replace("window ", "")
            win, thsd = int(params['window']), int(params['threshold'])
            print(f"computing {cross_type}, window={win}, thsd={thsd}")
            cross_idxs = []
            for animal in self.animals:
                if animal in self.all_crosses:
                    idx = reach_cross_type_window_index(self.all_crosses[animal], cross_type, win, thsd)
                else:
                    idx = np.nan
                cross_idxs.append(idx)
            self.summary_df[query_str] = cross_idxs
            return 0
        
        # first 15th percentile cross
        elif query_type == 'first percentile':
            print(f"computing {query_str}")
            percentile = float(params['percentile'])

            cross_idxs, percentile_values = [], []
            for animal in self.animals:
                if animal in self.all_crosses:
                    if not params['conditions']:
                        percentile_col = f"duration_{int(percentile)}th_percentile_cross"
                        idx, percentile_val = percentile_metric_learning(self.all_crosses[animal], percentile, "onladder_duration")
                    else:
                        percentile_col = f"duration_{int(percentile)}th_percentile_cross, {params['conditions']}"
                        conditions = condition_resolver(params['conditions'])
                        filtered_crosses = filter_cross_less_than_condition(self.all_crosses[animal], conditions)
                        print(f"With conditions {conditions}; {len(filtered_crosses)} out of {len(self.all_crosses[animal])} remains")
                        idx, percentile_val = percentile_metric_learning(filtered_crosses, percentile, "onladder_duration")
                else:
                    idx, percentile_val = np.nan, np.nan
                cross_idxs.append(idx)
                percentile_values.append(percentile_val)
            self.summary_df[query_str] = cross_idxs
            self.summary_df[percentile_col] = percentile_values
            return 0

        # "reach 2 23th percentile in 18 crosses"
        elif query_type == 'window percentile':
            percentile, win, thsd = int(params['percentile']), int(params['window']), int(params['threshold'])
            print(f"computing {percentile}th percentile, window={win}, thsd={thsd}")
            first_percentile_query = f"first {percentile}th percentile cross" # this return index
            duration_query = f"duration_{percentile}th_percentile_cross" # this return actual values
            if params['conditions']:
                conditions = condition_resolver(params['conditions'])
                first_percentile_query += f", {params['conditions']}"
                duration_query += f", {params['conditions']}"
                
            if duration_query not in self.summary_df.columns:
                self._compute_metric(first_percentile_query)
            cross_idxs = []
            for animal in self.animals:
                if animal in self.all_crosses:
                    percentile_thsd_sec = self.summary_df[duration_query][animal]
                    if not params['conditions']:
                        idx = reach_window_index_similarity(self.all_crosses[animal], "onladder_duration", win, thsd, percentile_thsd_sec)
                    else:
                        filtered_crosses = filter_cross_less_than_condition(self.all_crosses[animal], conditions)
                        # already did that in first percentile
                        # print(f"Using percentile thsd {round(percentile_thsd_sec,3)} to calculate windowed percentile")
                        idx = reach_window_index_similarity(filtered_crosses, "onladder_duration", win, thsd, percentile_thsd_sec)
                else:
                    idx = np.nan
                cross_idxs.append(idx)
            self.summary_df[query_str] = cross_idxs
            return 0

        # "first 10th percentile similarity to last-50"
        elif query_type == 'similarity first percentile':
            print(f"computing {query_str}")
            percentile, last_n = int(params['percentile']), int(params['last_n'])
            key = self.dist_to_last_n_key(last_n)
            
            cross_idxs, percentile_values = [], []
            for animal in self.animals:
                if animal in self.all_crosses:
                    if not params['conditions']:
                        percentile_col = f"{key}_{percentile}th_percentile_value"
                        idx, val = percentile_metric_learning(self.all_crosses[animal], percentile, key)
                    else:
                        conditions = condition_resolver(params['conditions'])
                        percentile_col = f"{key}_{percentile}th_percentile_value, {params['conditions']}"
                        filtered_crosses = filter_cross_less_than_condition(self.all_crosses[animal], conditions)
                        print(f"With conditions {conditions}; {len(filtered_crosses)} out of {len(self.all_crosses[animal])} remains")
                        idx, val = percentile_metric_learning(filtered_crosses, percentile, key)
                else:
                    idx, val = np.nan, np.nan
                cross_idxs.append(idx)
                percentile_values.append(val)
            self.summary_df[query_str] = cross_idxs
            self.summary_df[percentile_col] = percentile_values
            return 0
        
        # reach 3 15th percentile similarity to last-100 in 20 crosses
        elif query_type == 'similarity window percentile':
            percentile, win, thsd, last_n = int(params['percentile']), int(params['window']), int(params['threshold']), int(params['last_n'])
            key = self.dist_to_last_n_key(last_n)
            first_query = f"first {percentile}th percentile similarity to last-{last_n}" # return index
            duration_query = f"{key}_{percentile}th_percentile_value" # return actual values
            if params['conditions']:
                conditions = condition_resolver(params['conditions'])
                first_query += f", {params['conditions']}"
                duration_query += f", {params['conditions']}"

            if duration_query not in self.summary_df.columns:
                self._compute_metric(first_query)
            cross_idxs = []
            for animal in self.animals:
                if animal in self.all_crosses:
                    percentile_thsd = self.summary_df[duration_query][animal]
                    if not params['conditions']:
                        idx = reach_window_index_similarity(self.all_crosses[animal], key, win, thsd, percentile_thsd)
                    else:
                        filtered_crosses = filter_cross_less_than_condition(self.all_crosses[animal], conditions)
                        # already did that in similarity first percentile
                        # print(f"Using similarity percentile thsd {round(percentile_thsd,3)} to calculate windowed percentile")
                        idx = reach_window_index_similarity(filtered_crosses, key, win, thsd, percentile_thsd)
                else:
                    idx = np.nan
                cross_idxs.append(idx)
            self.summary_df[query_str] = cross_idxs
            return 0

        # "first below 10 similarity to last-50"
        elif query_type == 'similarity first absolute':
            print(f"computing {query_str}")
            sim_thsd, last_n = float(params['absolute_similarity']), int(params['last_n'])
            key = self.dist_to_last_n_key(last_n)
            cross_idxs = []
            for animal in self.animals:
                if animal in self.all_crosses:
                    if not params['conditions']:
                        similarity_vals = [cd[key] for cd in self.all_crosses[animal]]
                    else:
                        conditions = condition_resolver(params['conditions'])
                        filtered_crosses = filter_cross_less_than_condition(self.all_crosses[animal], conditions)
                        print(f"With conditions {conditions}; {len(filtered_crosses)} out of {len(self.all_crosses[animal])} remains")
                        similarity_vals = [cd[key] for cd in filtered_crosses]
                    idx, _ = first_below_thsd(similarity_vals, sim_thsd)
                else:
                    idx, _ = np.nan, np.nan
                cross_idxs.append(idx)
            self.summary_df[query_str] = cross_idxs
            return 0

        # reach 3 below 10 similarity to last-100 in 20 crosses
        elif query_type == 'similarity window absolute':
            sim_thsd, win, count_thsd, last_n = float(params['absolute_similarity']), int(params['window']), int(params['threshold']), int(params['last_n'])
            key = self.dist_to_last_n_key(last_n)
            cross_idxs = []
            for animal in self.animals:
                if animal in self.all_crosses:
                    if not params['conditions']:
                        idx = reach_window_index_similarity(self.all_crosses[animal], key, win, count_thsd, sim_thsd)
                    else:
                        conditions = condition_resolver(params['conditions'])
                        filtered_crosses = filter_cross_less_than_condition(self.all_crosses[animal], conditions)
                        idx = reach_window_index_similarity(filtered_crosses, key, win, count_thsd, sim_thsd)
                else:
                    idx = np.nan
                cross_idxs.append(idx)
            self.summary_df[query_str] = cross_idxs
            return 0


        # "reach lowest mean with window 10"
        # "reach lowest mean with window 10 only trot, walk, stall and sniff"
        elif query_type == 'reach lowest window mean':
            stat_type = params['stat']
            window_size = int(params['window'])
            types_str = params.get('types')
            if types_str:
                allowed_types = [t.strip() for t in types_str.split(",")]
            else:
                allowed_types = None
            print(f"Computing lowest {stat_type} window, window={window_size}, types={allowed_types}")
            cross_idxs = []
            step_size = int(window_size/2) # used later
            for animal in self.animals:
                if animal in self.all_crosses:
                    idx, _ = reach_lowest_window_mean(
                        self.all_crosses[animal],
                        window_size=window_size,
                        num_windows=int(500 / step_size),
                        stat_type=stat_type,
                        allowed_types=allowed_types
                    )
                else:
                    idx = np.nan
                cross_idxs.append(idx)
            self.summary_df[query_str] = cross_idxs
            return 0

        # reach 15th percentile window-20 mean
        # reach 15th percentile window-20 mean only trot, walk, stall and sniff
        elif query_type == 'window stat reach percentile':
            stat_type = params['stat']
            window_size = int(params['window'])
            percentile = int(params['percentile'])
            types_str = params.get('types')
            if types_str:
                allowed_types = [t.strip() for t in types_str.split(",")]
            else:
                allowed_types = None
            print(f"Computing {percentile}th window {stat_type}, window={window_size}, crosstypes={allowed_types}")
            cross_idxs = []
            for animal in self.animals:
                if animal in self.all_crosses:
                    idx, _ = window_stat_reach_percentile(
                        self.all_crosses[animal],
                        window_size=window_size,
                        percentile=percentile,
                        stat_type=stat_type,
                        allowed_types=allowed_types
                    )
                else:
                    idx = np.nan
                cross_idxs.append(idx)
            self.summary_df[query_str] = cross_idxs
            return 0
        
        else:
            print(f"Unknown query type: {query_str}. Not doing anything.")
            return 1
            
    def query(self, query_str: str) -> pd.Series:
        error_code = 0
        if query_str not in self.summary_df.columns:
            error_code = self._compute_metric(query_str)
        if error_code:
            raise ValueError("Illegal query string")
        return self.summary_df[query_str]
