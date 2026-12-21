"""SCFF27 Q2a: injection is reproducible, labels are complete, originals stay untouched, IF never sees labels."""
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "paper"))
pytest.importorskip("scipy")
q = pytest.importorskip("scff_q2a_anomalies")


@pytest.fixture(scope="module")
def base():
    cfg = q.load_config()
    fmaps, _ = q.factor_maps()
    return q.add_expected(q.base_records(cfg), fmaps, cfg["base"]["sf_claim"], cfg["base"]["gwp_ch4"])


def test_base_is_the_73_real_records(base):
    assert len(base) == 73 and base.site.nunique() == 36
    assert not base.duplicated(["site", "season", "year_proxy"]).any()
    assert base.evidence_id.is_unique


@pytest.mark.parametrize("atype,k", [("inflated_claim", 2.0), ("phantom_awd", 1.0),
                                     ("duplicate_evidence", 1.0), ("duplicate_field_season", 1.0)])
@pytest.mark.parametrize("rate", [0.05, 0.10])
def test_same_seed_same_set_and_labels(base, atype, k, rate):
    before = base.copy()
    a, log = q.inject(base, 7, rate, atype, k)
    b, _ = q.inject(base, 7, rate, atype, k)
    assert q.set_hash(a) == q.set_hash(b)
    assert base.equals(before)                       # originals untouched
    n = q.n_inject(len(base), rate)
    assert (a.label == atype).sum() == n == len(log)
    assert (a.label == "none").sum() == len(base) - n
    assert set(a.loc[a.label == atype, "strength"]) == {k}


def test_same_rows_across_types(base):
    rows = {t: set(q.inject(base, 3, 0.10, t, 1.5 if t == "inflated_claim" else 1.0)[0].query("label != 'none'").row_id)
            for t in q.TYPE_CODE}
    assert len({frozenset(r) for r in rows.values()}) == 1


def test_inflation_and_registry(base):
    d, log = q.inject(base, 11, 0.10, "inflated_claim", 3.0)
    for r in log:
        assert np.isclose(r["claim_after"], 3.0 * r["claim_before"])
    for t in ["duplicate_evidence", "duplicate_field_season"]:
        d, _ = q.inject(base, 11, 0.10, t, 1.0)
        ev, fs, _ = q.registry_flags(d)
        flagged = ev | fs
        assert flagged[(d.label == t).to_numpy()].all() and not flagged[(d.label == "none").to_numpy()].any()


def test_if_features_have_no_labels(base):
    d, _ = q.inject(base, 1, 0.10, "inflated_claim", 2.0)
    d = q.add_expected(d, q.factor_maps()[0], 0.55, 28)
    X = q.if_features(d)
    assert X.shape == (73, 3)
    assert np.allclose(X[:, 0], d.claim_per_ha)      # claim, ratio, days only
