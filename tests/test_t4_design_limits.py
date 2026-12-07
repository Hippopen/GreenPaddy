"""
T4-08 and T4-09 (W5-26): edge-of-design cards of the Week 4 report, Section D.
These show limits of the design that no on-chain check can remove; they are documented, not fixed.

T4-08  A colluding verifier approves an inflated claim that is under the cap (report R02454):
       the mint succeeds. The transaction hash is written into the test log (stdout with -s, and
       the JUnit properties) next to the report's risk score and flags from results/raw/risk_scores.csv
       (final export of W5-20; the first run used the Week 4 pilot file, DEVIATIONS D10).
T4-09  With a leaked registry salt, all 50 registered field IDs are recovered by hashing the
       499,500 candidate IDs; without the salt none are. T4-02 still holds afterwards: the same plot
       for a second cooperative reverts "field exists", and a report by anyone else "not cooperative".

The cases use the same functions as scripts/run_t4_design_limits.py and the values in
configs/T4-08.yaml and configs/T4-09.yaml (public test salts and the demo verifier key only).

Run (Anvil):  ape test tests/test_t4_design_limits.py --network ethereum:local:foundry -s
"""
import importlib.util
from pathlib import Path

import ape

from gp_helpers import CREDIT, SEASON, VERIFIER, field_hash

ROOT = Path(__file__).resolve().parents[1]


def load_script():
    spec = importlib.util.spec_from_file_location("gp_t4_design_limits",
                                                  ROOT / "scripts" / "run_t4_design_limits.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_colluding_verifier_under_cap(chain, credit, admin, coop, record_property):
    m = load_script()
    cfg = m.load_config("T4-08")
    assert VERIFIER.address == m.DEMO_VERIFIER.address        # same public demo verifier as conftest
    supply_before = credit.totalSupply()

    res = m.colluding_verifier(credit, admin, coop, chain.chain_id, cfg)
    risk = m.risk_context(cfg)

    # The inflated claim is under the cap, so every on-chain check passes and the mint succeeds.
    assert res["revert"] is None, res["revert"]
    assert res["amount"] == 64_866 * 10**15 < res["cap"] == 71_820 * 10**15
    assert res["balance"] == res["amount"]
    assert res["supply"] - supply_before == res["amount"]
    # Only the off-chain screen sees it: the risk score and flags of R02454 (final W5-20 scores;
    # the Week 4 pilot had 0.6239 against 0.5441, with the same flags).
    assert m.risk_file(cfg) == "results/raw/risk_scores.csv"
    assert risk["risk_score"] == 0.6093 and risk["risk_threshold"] == 0.5553
    assert risk["risk_score"] > risk["risk_threshold"]
    assert risk["flag"] == risk["flag_ai"] == risk["flag_rule"] == 1
    assert risk["split"] == "test" and res["report"]["fraud_type"] == "inflated_claim"

    tx = m.tx_hash(res["mint"])
    line = m.risk_line(tx, risk)
    print("\n" + line)
    record_property("tx_hash", tx)
    record_property("credits_minted", res["amount"] / CREDIT)
    for key in ("risk_score", "risk_threshold", "flag", "flag_rule", "flag_registry", "flag_ai"):
        record_property(key, risk[key])


def test_leaked_salt_privacy_only(chain, project, admin, coop, coop_b, attacker, record_property):
    m = load_script()
    cfg = m.load_config("T4-09")
    run = cfg["run"]
    ids = m.pick_fields(cfg)
    candidates = m.candidate_ids(cfg["candidate_space"])
    assert len(ids) == len(set(ids)) == 50 and len(candidates) == 499_500
    assert set(ids) <= set(candidates)

    credit = project.GreenPaddyCredit.deploy(sender=admin)          # only these 50 fields
    m.register_fields(credit, admin, coop, ids, run["salt"], run["registered_area"])
    hashes = m.registered_hashes(credit, chain)
    assert len(hashes) == 50

    # The brute force uses the contract's formula directly; check it equals greenpaddy's field_hash.
    assert all(field_hash(i, run["salt"]) == m.keccak(text=f"{run['salt']}:{i}") for i in ids[:5])

    found, secs, n = m.brute_force(hashes, candidates, run["salt"])
    record_property("with_salt_recovered", len(found))
    record_property("with_salt_seconds", round(secs, 2))
    assert n == 499_500
    assert sorted(found.values()) == sorted(ids)                    # 50/50, every one correct
    for label, salt in (("unsalted", None), ("wrong_salt", run["wrong_salt"])):
        miss, secs, _ = m.brute_force(hashes, candidates, salt)
        record_property(f"{label}_recovered", len(miss))
        record_property(f"{label}_seconds", round(secs, 2))
        assert miss == {}                                           # 0/50 without the salt
    print(f"\nT4-09 recovered 50/50 with the salt, 0/50 unsalted and 0/50 with a wrong salt "
          f"({n:,} candidates per pass)")

    # T4-02 again, now that every ID is known: privacy is lost, credit safety is not.
    target = found[hashes[0]]
    h_again = field_hash(m.respell(target), run["salt"])
    assert h_again == hashes[0]
    with ape.reverts("field exists"):
        credit.registerField(h_again, coop_b.address, run["registered_area"], sender=admin)
    with ape.reverts("not cooperative"):
        credit.submitReport(h_again, SEASON, CREDIT, m.keccak(text="T4-09 evidence"), sender=attacker)
    assert credit.fieldCooperative(h_again) == coop.address
