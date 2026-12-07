#!/usr/bin/env python3
"""The brain's portable scorer — pure stdlib, no sklearn needed at runtime.

Supports two model formats in brain_model.json:
  * v2 (legacy): gradient-boosting trees exported by train_export.py.
  * v5: RBF SVM (decision = sum_i coef_i * exp(-gamma*||x - sv_i||^2)
    + intercept, on StandardScaler-scaled features) with a Platt sigmoid
    fitted on inner-CV decision values — see svm_model.py. Probability
    reproduces the reference implementation to ~1e-13.

Decision rule used by the dashboard: prob >= threshold -> TAKE
(threshold stored in the model file; 0.60 for both v2 and v5).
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


def _gb_probability(m, features):
    x = [float(features[f]) for f in FEATURES]
    raw = m["init_log_odds"] + m["learning_rate"] * sum(
        _tree_value(t, x) for t in m["trees"])
    return 1.0 / (1.0 + math.exp(-raw))


def _svm_probability(m, features):
    sv = m["svm"]
    names = m["features"]
    xs = [(float(features[f]) - sv["scaler_mean"][i]) / sv["scaler_scale"][i]
          for i, f in enumerate(names)]
    f = sv["intercept"]
    gamma = sv["gamma"]
    for coef, vec in zip(sv["dual_coef"], sv["support_vectors"]):
        d2 = 0.0
        for a, b in zip(xs, vec):
            d = a - b
            d2 += d * d
        f += coef * math.exp(-gamma * d2)
    z = sv["platt_a"] * f + sv["platt_b"]
    if z >= 0:
        e = math.exp(-z)
        return e / (1.0 + e)
    return 1.0 / (1.0 + math.exp(z))


def brain_probability(features):
    """features: dict with the model's feature keys. Returns prob 0..1."""
    m = _load()
    if "svm" in m:
        return _svm_probability(m, features)
    return _gb_probability(m, features)


def brain_decision(features):
    m = _load()
    thr = float(m.get("threshold", TAKE_THRESHOLD))
    p = brain_probability(features)
    return {"probability": round(p, 3), "take": p >= thr, "threshold": thr}
