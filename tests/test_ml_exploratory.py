"""Exploratory ML analyses (D28): per-report T1-01 predictions reproduce the registered aggregates,
the recall split partitions the six fraud types, and the bootstrap helpers are consistent.
Reads committed files only (no model fitting)."""
import importlib.util
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

pytest.importorskip("scipy")  # scripts/ml_results.py needs scipy (results environment, not the chain one)

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("ml_exploratory", ROOT / "scripts" / "ml_exploratory.py")
mx = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mx)

METHOD = {"rule": "rule", "if": "isolation_forest", "registry": "registry", "combined": "combined"}


@pytest.fixture(scope="module")
def pred():
    return pd.read_csv(mx.PRED)


@pytest.fixture(scope="module")
def registered():
    r = pd.read_csv(ROOT / "results" / "raw" / "T1-01_runs.csv")
    return r[(r["status"] == "ok") & (r["dataset"] == "v2-seed42")]


def test_shape(pred):
    assert len(pred) == 5 * 1000 and sorted(pred["seed"].unique()) == [1, 2, 3, 4, 5]
    assert pred.groupby("seed")["is_fraud"].sum().eq(50).all()
    assert set(pred["run_type"]) == {"exploratory"} and set(pred["git_commit"]) == {"499c8e6"}
    for c in ["report_id", "field_id", "season", "year", "fraud_type", "is_fraud", "seed", "rule", "if",
              "registry", "combined", "if_score"]:
        assert c in pred.columns


def test_combined_is_or_of_layers(pred):
    assert (pred["combined"] == (pred["rule"] | pred["if"] | pred["registry"])).all()


def test_reproduces_registered_aggregates(pred, registered):
    for (seed, layer), want in [((s, k), None) for s in range(1, 6) for k in mx.LAYERS]:
        g = pred[pred.seed == seed]
        st = mx.layer_stats(g, layer)
        r = registered[(registered["method"] == METHOD[layer]) & (registered["seed"] == seed)
                       & (registered["fraud_type"] == "all")].set_index("metric")["value"]
        assert round(st["recall_all"], 6) == round(r["recall"], 6)
        assert round(st["precision"], 6) == round(r["precision"], 6)
        assert round(st["review_share"], 6) == round(r["review_share"], 6)
        for t in mx.GROUP_A + mx.GROUP_B:
            det = registered[(registered["method"] == METHOD[layer]) & (registered["seed"] == seed)
                             & (registered["fraud_type"] == t)]["detected"].iloc[0]
            assert int(g.loc[g.fraud_type == t, layer].sum()) == int(det)


def test_groups_partition_fraud_types():
    assert not set(mx.GROUP_A) & set(mx.GROUP_B)
    assert set(mx.GROUP_A) | set(mx.GROUP_B) == {
        "inflated_claim", "phantom_awd", "duplicate_evidence", "inflated_area", "slight_inflation",
        "duplicate_field"}


def test_split_values(pred):
    d = mx.split_by_seed(pred)
    reg = d[d.layer == "registry"]
    assert (reg["recall_group_a"] == 1).all() and (reg["recall_group_b"] == 0).all()
    m = d.groupby("layer")["flagged"].mean()
    assert m["registry"] == 38 and abs(m["if"] - 33.8) < 1e-9 and m["rule"] == 11
    assert abs(m["combined"] - 69.4) < 1e-9


def test_bootstrap_helpers():
    fields = np.array(["F1", "F1", "F2", "F3", "F3", "F3"])
    W, n = mx.boot_weights(fields, n_boot=50, seed=1)
    W2, _ = mx.boot_weights(fields, n_boot=50, seed=1)
    assert n == 3 and W.shape == (50, 6) and (W == W2).all()
    assert (W[:, 0] == W[:, 1]).all() and (W[:, 3] == W[:, 5]).all()   # one field, one weight
    y = np.array([1, 0, 1, 0, 0, 1], dtype=float)
    fl = np.array([1, 1, 0, 0, 0, 1], dtype=float)
    m = mx.weighted_metrics(np.ones((1, 6)), fl, y)
    assert m["recall"][0] == pytest.approx(2 / 3) and m["precision"][0] == pytest.approx(2 / 3)
    assert m["review_share"][0] == pytest.approx(0.5)


def test_bootstrap_table_matches_registered_seed_ci():
    t = pd.read_csv(ROOT / "results" / "tables" / "Tab_E1_bootstrap_ci.csv")
    p = pd.read_csv(ROOT / "results" / "tables" / "Tab_T1-01_paired.csv")
    d = t[t.metric == "f1_difference"].iloc[0]
    r = p[(p.comparison == "combined - rule") & (p.metric == "f1")].iloc[0]
    assert d.seed_t_ci95_low == pytest.approx(r.ci95_low) and d.seed_t_ci95_high == pytest.approx(r.ci95_high)
    assert set(t["n_boot"]) == {2000} and set(t["boot_seed"]) == {20261212}
    rec = t[(t.layer == "combined") & (t.metric == "recall")].iloc[0]
    assert rec.mean_5_seeds >= 0.65                                  # H2a, registered rule
    assert rec.boot_ci95_low <= rec.mean_5_seeds <= rec.boot_ci95_high
