"""SCFF27 P-29: the VROD replay plan (no chain). scripts/replay/replay_vrod.py."""
import copy
import importlib.util
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("replay_vrod", ROOT / "scripts" / "replay" / "replay_vrod.py")
rv = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rv)
CFG = yaml.safe_load(rv.CONFIG.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def plan():
    return rv.build_plan(CFG, {})


def test_plan_checks_pass(plan):
    lines, ok = rv.check_plan(*plan, CFG)
    assert ok, "\n".join(lines)


def test_plan_counts(plan):
    events = plan[3]
    kinds = [e["kind"] for e in events]
    assert (kinds.count("register"), kinds.count("issuance"), kinds.count("retirement")) == (29, 84, 105)
    # A registration precedes every issuance of its project; a batch's issuance precedes its retirements.
    seen = set()
    for e in events:
        if e["kind"] == "register":
            seen.add(e["project"])
        elif e["kind"] == "issuance":
            assert e["project"] in seen
            seen.add((e["project"], e["batch"]))
        else:
            assert (e["project"], e["batch"]) in seen


def test_split_verra_batch_is_minted_once(plan):
    events = plan[3]
    vcs2917 = [e for e in events if e["project"] == "VCS2917"]
    issue = [e for e in vcs2917 if e["kind"] == "issuance"]
    rets = [e for e in vcs2917 if e["kind"] == "retirement"]
    assert len(issue) == 1 and issue[0]["credits"] == 60_000 and issue[0]["season"] == 20181
    assert [(r["credits"], r["retire_type"]) for r in rets] == [(130, "retirement"), (59_870, "cancellation")]


def test_placeholder_area_never_binds(plan):
    events = plan[3]
    largest = {}
    for e in events:
        if e["kind"] == "issuance":
            largest[e["project"]] = max(largest.get(e["project"], 0), e["credits"])
    for e in events:
        if e["kind"] == "register":
            cap = round(e["area_ha"] * 100) * 6 * 10**18 // 100      # the contract's integer cap
            assert cap >= largest[e["project"]] * 10**18


def test_areas_override():
    events = rv.build_plan(CFG, {"VCS2917": (1.0, "test")})[3]
    reg = next(e for e in events if e["kind"] == "register" and e["project"] == "VCS2917")
    assert (reg["area_ha"], reg["area_source"]) == (1.0, "test")


def test_pilot_selection(plan):
    events = rv.select(plan[3], CFG, use_all=False)
    assert {k for e in events for k in e["rows"]} == {
        rv.rowkey(r["source_sheet"], r["sheet_row"]) for r in CFG["pilot_rows"]}
    assert [e["kind"] for e in events].count("register") == 3


def test_partial_batch_is_refused(plan):
    cfg = copy.deepcopy(CFG)
    cfg["pilot_rows"] = [r for r in cfg["pilot_rows"] if r["sheet_row"] != 32439]   # half of VCS2917's batch
    with pytest.raises(SystemExit, match="part of the batch"):
        rv.select(plan[3], cfg, use_all=False)
