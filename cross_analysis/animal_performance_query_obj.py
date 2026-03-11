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

def get_animal(df, animal):
    return df["animal"] == animal

def get_status_str(df, status_str):
    return df["status"].str.contains(status_str, na=False)

def get_is_light(df, is_light=True):
    return df["is_light"] == is_light

# all filter functions need to be defined in this registry
FILTER_REGISTRY = {
    "d2_below_10": get_d2_below_10,
    "animal": get_animal,
    "status_str": get_status_str,
    "is_light": get_is_light,
    "col_below_x": get_col_below_x,
    "col_above_x": get_col_above_x,
}

def filter_df(df, filter_dict):
    mask = np.ones(len(df), dtype=bool)
    for filter_name, params in filter_dict.items():
        filter_fn = FILTER_REGISTRY[filter_name]
        mask &= filter_fn(df, **params)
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
    last_day_limit = crosses[-1]["start_time"] - timedelta(hours = 24)
    
    all_values = np.array([cd.get(key, np.nan) for cd in crosses])
    baseline_values = np.array([cd.get(key, np.nan) for cd in crosses if cd["start_time"] > last_day_limit])
    
    baseline_values = baseline_values[~np.isnan(baseline_values)]
    all_values = all_values[~np.isnan(all_values)]
    
    percentile_value = np.percentile(baseline_values, percentile)
    return first_below_thsd(all_values, percentile_value)

def reach_window_index_similarity(all_crosses, key, window, thsd, threshold_value):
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

# fixed values from other notebooks
last_strike_duration_dict = { # from D2_preyCapture/pray_capture_last_strike.ipynb
    "RCC00036": 4.287, "RCC00040": 2.469, "RCC00042": 1.761, "RCC00043": 1.498, "RCC00052": 3.645, "RCC00059": 2.743,
    "RCC00083": 3.746, "RCC00094": 5.737, "RCC00095": 1.783, "RCC00098": 1.931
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
            'first percentile': re.compile(r'^first (?P<percentile>\d+)th percentile cross$'),
            'window percentile': re.compile(r'^reach (?P<threshold>\d+) (?P<percentile>\d+)th percentile in (?P<window>\d+) crosses$'),
            
            'similarity first percentile': re.compile(r'^first (?P<percentile>\d+)th percentile similarity to last-(?P<last_n>\d+)$'),
            'similarity first absolute': re.compile(r'^first below (?P<absolute_similarity>\d+) similarity to last-(?P<last_n>\d+)$'),
            'similarity window percentile': re.compile(
                r'^reach (?P<threshold>\d+) (?P<percentile>\d+)th percentile similarity to last-(?P<last_n>\d+) in (?P<window>\d+) crosses$'
            ),
            'similarity window absolute': re.compile(
                r'^reach (?P<threshold>\d+) below (?P<absolute_similarity>\d+) similarity to last-(?P<last_n>\d+) in (?P<window>\d+) crosses$'
            ),
            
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
            r = {"animal": animal}
            r["last strike learning rate"] = last_strike_duration_dict.get(animal, np.nan)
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
                    # end = 1400
                    # with open(f"{tmp_loc}/pairwise_dist_first{end}_{animal}Ladder.pkl", 'rb') as file:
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

        # "reach 2 23th percentile in 18 crosses"
        elif query_type == 'window percentile':
            percentile, win, thsd = int(params['percentile']), int(params['window']), int(params['threshold'])
            print(f"computing {percentile}th percentile, window={win}, thsd={thsd}")
            first_percentile_query = f"first {percentile}th percentile cross"
            duration_query = f"duration_{percentile}th_percentile_cross"
            if duration_query not in self.summary_df.columns:
                self._compute_metric(first_percentile_query)
            cross_idxs = []
            for animal in self.animals:
                if animal in self.all_crosses:
                    percentile_thsd_sec = self.summary_df[duration_query][animal]
                    idx = reach_window_index_similarity(self.all_crosses[animal], "onladder_duration", win, thsd, percentile_thsd_sec)
                else:
                    idx = np.nan
                cross_idxs.append(idx)
            self.summary_df[query_str] = cross_idxs
            return 0

        # reach 3 15th percentile similarity to last-100 in 20 crosses
        elif query_type == 'similarity window percentile':
            percentile, win, thsd, last_n = int(params['percentile']), int(params['window']), int(params['threshold']), int(params['last_n'])
            key = f"min_dist_to_last_{last_n}_crosses"
            first_query = f"first {percentile}th percentile similarity to last-{last_n}"
            duration_query = f"{key}_{percentile}th_percentile_value"
            if duration_query not in self.summary_df.columns:
                self._compute_metric(first_query)
            cross_idxs = []
            for animal in self.animals:
                if animal in self.all_crosses:
                    percentile_thsd = self.summary_df[duration_query][animal]
                    idx = reach_window_index_similarity(self.all_crosses[animal], key, win, thsd, percentile_thsd)
                else:
                    idx = np.nan
                cross_idxs.append(idx)
            self.summary_df[query_str] = cross_idxs
            return 0

        # reach 3 below 10 similarity to last-100 in 20 crosses
        elif query_type == 'similarity window absolute':
            sim_thsd, win, count_thsd, last_n = int(params['absolute_similarity']), int(params['window']), int(params['threshold']), int(params['last_n'])
            key = f"min_dist_to_last_{last_n}_crosses"
            cross_idxs = []
            for animal in self.animals:
                if animal in self.all_crosses:
                    values = [cd[key] for cd in self.all_crosses[animal]]
                    idx, _ = first_below_thsd(values, sim_thsd)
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
                    idx, percentile_val = percentile_metric_learning(self.all_crosses[animal], percentile, "onladder_duration")
                else:
                    idx, percentile_val = np.nan, np.nan
                cross_idxs.append(idx)
                percentile_values.append(percentile_val)
            self.summary_df[query_str] = cross_idxs
            self.summary_df[f"duration_{int(percentile)}th_percentile_cross"] = percentile_values
            return 0

        # "first 10th percentile similarity to last-50"
        elif query_type == 'similarity first percentile':
            print(f"computing {query_str}")
            percentile, last_n = float(params['percentile']), int(params['last_n'])
            key = f"min_dist_to_last_{last_n}_crosses"
            cross_idxs, percentile_values = [], []
            for animal in self.animals:
                if animal in self.all_crosses:
                    idx, val = percentile_metric_learning(self.all_crosses[animal], percentile, key)
                else:
                    idx, val = np.nan, np.nan
                cross_idxs.append(idx)
                percentile_values.append(val)
            self.summary_df[query_str] = cross_idxs
            self.summary_df[f"{key}_{int(percentile)}th_percentile_value"] = percentile_values
            return 0

        # "first below 10 similarity to last-50"
        elif query_type == 'similarity first absolute':
            print(f"computing {query_str}")
            sim_thsd, last_n = float(params['absolute_similarity']), int(params['last_n'])
            key = f"min_dist_to_last_{last_n}_crosses"
            cross_idxs = []
            for animal in self.animals:
                if animal in self.all_crosses:
                    values = [cd[key] for cd in self.all_crosses[animal]]
                    idx, _ = first_below_thsd(values, sim_thsd)
                else:
                    idx, _ = np.nan, np.nan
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
