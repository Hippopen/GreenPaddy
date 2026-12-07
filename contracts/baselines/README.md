# Baseline contracts (experimental controls)

These are **not part of GreenPaddy** and are never deployed to Sepolia. Each one removes a single
GreenPaddy rule so the Week 5 experiments can measure what that rule is worth (Week 4 report,
Appendix B):

| Contract | Removes | Used in | Hypothesis |
|---|---|---|---|
| `BaselineMint.vy` | registry, public report, nonce, evidence and once-per-field-season checks; chain and contract binding (signature over `to, amount` only) | T1-03 | H3e |
| `BaselineRetire.vy` | burning on retirement (event only, balance kept) | T1-04 | H3f |
| `BaselineReport.vy` | hash-only storage (stores raw field ID, owner name, coordinates and the evidence file) | T1-05 | H3g |

Smoke tests: `ape test tests/test_baselines.py`. The registered runs are made after the `m2-freeze` tag.
