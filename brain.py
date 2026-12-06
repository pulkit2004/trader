#!/usr/bin/env python3
"""The brain's portable scorer — pure stdlib, no sklearn needed at runtime.

Loads brain_model.json (a gradient-boosting ensemble exported by
train_export.py) and returns P(trade hits its 1R target) for a feature
dict. Runs anywhere Python 3 runs, including the user's Mac with no pip
installs. Decision rule used by the dashboard: prob >= 0.60 -> TAKE.
"""
import json
import math
import os

_HERE = os.path.dirname(os.path.abspath(__file__))
_model = None

FEATURES = ["body_pct", "relvol_open", "relvol_bar", "gap_atr", "orwidth_atr",
            "entry_min", "prev_ret", "nr7", "dist_above_or_pct"]
TAKE_THRESHOLD = 0.60


def _load():
    global _model
    if _model is None:
        with open(os.path.join(_HERE, "brain_model.json")) as fh:
            _model = json.load(fh)
    return _model


def _tree_value(node, x):
    while "leaf" not in node:
        node = node["left"] if x[node["f"]] <= node["t"] else node["right"]
    return node["leaf"]


def brain_probability(features):
    """features: dict with the FEATURES keys. Returns probability 0..1."""
    m = _load()
    x = [float(features[f]) for f in FEATURES]
    raw = m["init_log_odds"] + m["learning_rate"] * sum(
        _tree_value(t, x) for t in m["trees"])
    return 1.0 / (1.0 + math.exp(-raw))


def brain_decision(features):
    p = brain_probability(features)
    return {"probability": round(p, 3), "take": p >= TAKE_THRESHOLD,
            "threshold": TAKE_THRESHOLD}
