"""
dapp/config.py risk_scores_file: the Verifier page reads the final W5-20 export
(results/raw/risk_scores.csv); the Week 4 file is only a fallback, labelled "pilot".
config.py uses the standard library only, so it is loaded here without Streamlit.
"""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("gp_dapp_config", ROOT / "dapp" / "config.py")
config = importlib.util.module_from_spec(spec)
spec.loader.exec_module(config)


def test_final_risk_scores_by_default():
    assert config.RISK_SCORES_PATH == ROOT / "results" / "raw" / "risk_scores.csv"
    assert config.risk_scores_file() == (config.RISK_SCORES_PATH, "final")


def test_week4_file_only_as_labelled_pilot(tmp_path):
    final, pilot = tmp_path / "final.csv", tmp_path / "pilot.csv"
    assert config.risk_scores_file(final, pilot) == (final, "final")      # neither exists: the page says "not found"
    pilot.write_text("report_id,risk_score\n", encoding="utf-8")
    assert config.risk_scores_file(final, pilot) == (pilot, "pilot")
    final.write_text("report_id,risk_score\n", encoding="utf-8")
    assert config.risk_scores_file(final, pilot) == (final, "final")
