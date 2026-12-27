"""SCFF27 P-29: the VROD replay plan (no chain). scripts/replay/replay_vrod.py."""
import copy
import importlib.util
import subprocess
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


def test_placeholder_area_sits_at_the_cap(plan):
    events = plan[3]
    largest = {}
    for e in events:
        if e["kind"] == "issuance":
            largest[e["project"]] = max(largest.get(e["project"], 0), e["credits"])
    for e in events:
        if e["kind"] == "register":
            area = round(e["area_ha"] * 100)
            cap = lambda x: x * 6 * 10**18 // 100                    # the contract's integer cap
            assert cap(area) >= largest[e["project"]] * 10**18 > cap(area - 1)      # 0.01 ha less is refused
            if e["registry"] == "Verra":
                assert cap(area) == 60_000 * 10**18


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


# ---------------------------------------------------------------- seasons per year (D32)
def test_rules_are_fixed_in_the_config():
    assert CFG["season_rules"] == {"strict": {"k": 1, "use_pdd": False}, "pdd_else_1": {"k": 1, "use_pdd": True},
                                   "pdd_else_2": {"k": 2, "use_pdd": True}}


def test_split_is_even_in_whole_credits():
    assert rv.split_even(60_000, 2) == [30_000, 30_000]
    assert rv.split_even(7, 2) == [4, 3] and rv.split_even(1, 2) == [1] and rv.split_even(8, 3) == [3, 3, 2]


def test_two_seasons_halve_the_area_the_cap_needs():
    plan = rv.build_plan(CFG, {}, "pdd_else_2")
    lines, ok = rv.check_plan(*plan, CFG, "pdd_else_2")
    assert ok, "\n".join(lines)
    assert any("5,000 ha" in x for x in lines)
    issue = [e for e in plan[3] if e["project"] == "VCS2917" and e["kind"] == "issuance"]
    assert [(e["season"], e["credits"]) for e in issue] == [(20181, 30_000), (20182, 30_000)]
    assert len({e["evidence_text"] for e in plan[3] if e["kind"] == "issuance"}) == 168        # 84 batches x 2


def test_pdd_value_wins_only_in_the_pdd_runs():
    cfg = {**CFG, "pdd_seasons": {"VCS2917": {"k": 3, "source": "test"}}}
    assert [rv.seasons_per_year(cfg, r, "VCS2917") for r in ("strict", "pdd_else_1", "pdd_else_2")] == [1, 3, 3]
    for bad in ({"k": 2}, {"k": 2, "source": " "}, {"k": 4, "source": "test"}):
        with pytest.raises(SystemExit):
            rv.seasons_per_year({**CFG, "pdd_seasons": {"VCS2917": bad}}, "pdd_else_2", "VCS2917")


# ---------------------------------------------------------------- no placeholder in a final result
def test_placeholder_or_uncommitted_area_is_not_final(plan, tmp_path, monkeypatch):
    assert "placeholder" in rv.area_problem(plan[3], "")
    projects = [e["project"] for e in plan[3] if e["kind"] == "register"]
    one_missing = rv.build_plan(CFG, {p: (20_000.0, "test") for p in projects[1:]})[3]
    assert projects[0] in rv.area_problem(one_missing, "")
    everything = rv.build_plan(CFG, {p: (20_000.0, "test") for p in projects})[3]
    assert "not committed" in rv.area_problem(everything, tmp_path / "areas.csv")
    monkeypatch.setattr(rv, "committed", lambda path: True)
    assert rv.area_problem(everything, "areas.csv") == ""


def test_committed_means_in_head_and_unchanged(tmp_path, monkeypatch):
    monkeypatch.setattr(rv, "ROOT", tmp_path)
    git = lambda *x: subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *x], cwd=tmp_path, check=True,
                                    capture_output=True)
    f = tmp_path / "areas.csv"
    f.write_text("a\n")
    git("init")
    assert not rv.committed(f)
    git("add", "areas.csv")
    assert not rv.committed(f)
    git("commit", "-m", "x")
    assert rv.committed(f)
    f.write_text("b\n")
    assert not rv.committed(f)


def test_run_all_stops_on_a_placeholder():
    import argparse
    a = argparse.Namespace(all=True, pilot=False, areas="", season_rule="strict", label="")
    with pytest.raises(SystemExit, match="no final result.*placeholder"):
        rv.cmd_run(CFG, a)


def test_areas_file_needs_a_positive_area_and_a_source(tmp_path):
    f = tmp_path / "areas.csv"
    for row in ("VCS2917,0,x", "VCS2917,,x", "VCS2917,5,", "VCS2917,5,x\nVCS2917,6,x"):
        f.write_text("vrod_project_id,area_ha,source\n" + row + "\n", encoding="utf-8")
        with pytest.raises(SystemExit):
            rv.read_areas(f)
