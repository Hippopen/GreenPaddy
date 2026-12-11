"""E5-lite (exploratory, D29): the committed raw file reproduces the registered rule at t = s = Tier 2,
and the cost-per-tonne table follows from results/raw/T5_gas.csv. Reads committed files only (no chain)."""
import importlib.util
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("e5_lite", ROOT / "scripts" / "e5_lite.py")
e5 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(e5)

RAW = ROOT / "results" / "raw" / "E5_factor_mismatch.csv"


@pytest.fixture(scope="module")
def raw():
    return pd.read_csv(RAW)


def test_shape_and_labels(raw):
    assert len(raw) == 3 * 3 * 5 * 6                        # t x s x (all, 3 seasons, test) x metrics
    assert set(raw["run_type"]) == {"exploratory"} and set(raw["status"]) == {"ok"}
    assert (raw["numerator"] <= raw["denominator"]).all()


def test_tier2_cell_reproduces_registered_rule(raw):
    reg = pd.read_csv(ROOT / "results" / "raw" / "T1-01_runs.csv")
    reg = reg[(reg["method"] == "rule") & (reg["dataset"] == "v2-seed42") & (reg["split"] == "test")]
    cell = raw[(raw["true_factors"] == "tier2") & (raw["screen_factors"] == "tier2")
               & (raw["split"] == "test") & (raw["season"] == "all")].set_index("metric")
    pairs = {"precision": ("precision", "all"), "recall_all_fraud": ("recall", "all"),
             "review_share": ("review_share", "all"), "recall_inflated_claim": ("recall", "inflated_claim"),
             "recall_slight_inflation": ("recall", "slight_inflation")}
    for m, (rm, ft) in pairs.items():
        want = set(reg.loc[(reg["metric"] == rm) & (reg["fraud_type"] == ft), "value"].round(6))
        assert want == {round(cell.loc[m, "value"], 6)}, m


def test_matching_factors_give_the_same_flags(raw):
    """With t = s the factors cancel in claim / formula, so all three diagonal cells are identical."""
    diag = raw[raw["true_factors"] == raw["screen_factors"]]
    counts = diag.groupby(["season", "split", "metric"])[["numerator", "denominator"]].nunique()
    assert (counts == 1).all().all()


def test_cost_per_tonne_from_t5(tmp_path, monkeypatch):
    monkeypatch.setattr(e5, "TABLE_DIR", str(tmp_path))
    e5.cmd_cost(type("A", (), {"file": "results/raw/T5_gas.csv", "area_ha": 5.0, "t_per_ha": 1.75, "gwei": "1,5,20"})())
    out = pd.read_csv(tmp_path / "Tab_cost_per_tonne.csv").set_index(["network", "scope"])
    gas = pd.read_csv(ROOT / "results" / "raw" / "T5_gas.csv")
    mean = gas.groupby(["network", "function", "configuration"])["gas_used"].mean()
    for net in ("anvil", "anvil-amsterdam"):
        life = sum(mean[(net, f, c)] for f, c in e5.LIFECYCLE)
        market = life + sum(mean[(net, f, c)] for f, c in e5.MARKET)
        assert out.loc[(net, "lifecycle"), "gas_per_field_season"] == pytest.approx(life, abs=0.1)
        assert out.loc[(net, "lifecycle, list, buy"), "gas_per_field_season"] == pytest.approx(market, abs=0.1)
        assert out.loc[(net, "lifecycle"), "eth_per_tonne_at_5gwei"] == pytest.approx(life * 5e-9 / 8.75)
    committed = pd.read_csv(ROOT / "results" / "tables" / "Tab_cost_per_tonne.csv").set_index(["network", "scope"])
    pd.testing.assert_frame_equal(out, committed)
