# Phu — paper review handoff, 9 December 2026

PR #35 merges main `e80939c11301368b34130249390fee389b50e120`, including Nhi PR #34 and the final W1/W2 latency artifacts. The PR remains open for Dat to review and merge.

## Final retained results

- H3d: **Not supported**, matching main. Five of eight per-window medians are below 12 s (W1 report 11.49, mint 11.29, buy 11.28; W2 mint 11.32, retire 11.33), none above 24 s. All 80/80 measured transactions were included within 3 min. W1 ran late on 9 December, 10:36:36--10:54:36 ICT (D27); setup transactions are excluded.
- R6 retains 44/44 passing T3/T4 checks. Registered default-hardfork T5 supports H3a and H3c. Nhi ML tables/figures and R29–R50 are merged; their caveats in D25/D26 are retained.
- R15 cites the merged Nhi source and both latency windows. R51 indexes the descriptive dataset table; its source commit is refreshed after the main merge. All main result IDs remain present.

## Paper assembly

```bash
python scripts/build_phu_paper.py
```

Use `docs/week5/phu/main_overleaf.tex` as Overleaf main.tex and `docs/week5/phu/references.bib` beside it. The generated source embeds the repository sections/tables. The full dataset is integrated once from Nhi 60eb06e; split counts, eight sites, seasons, fraud mechanisms and the AR5 GWP attribution are retained. R12's scope table remains in the repository and is summarized in Related Work. The paper groups T5 cards; the CSV retains each ID.

Overleaf: https://www.overleaf.com/project/6b13ba06b0e7561057969190
Proof: `results/logs/paper_dataset_compile.txt` (updated after the final merged-source compile).

No class, font, margin or line-spacing changes. The accounting/model methods and frozen contracts are unchanged; only actual environment/window metadata is brought up to date.

## Dashboard

```bash
ape compile
streamlit run dapp/app.py
python scripts/check_dashboard.py --network sepolia --chunk-size 2000 --output results/logs/dashboard_check.json
```

The Dashboard reads events through head minus 3, retries the lagging-head error after 5 s before bisecting, shows totalSupply/report counts and the latest 20 transaction links. Normal risk data use `config.RISK_SCORES_PATH` or the explicit override; the Week 4 checkbox uses `config.RISK_SCORES_PILOT_PATH`. No read path signs transactions. Configure the existing ignored RPC environment locally; do not commit credentials. Prior Dashboard proofs remain in `results/logs/dashboard_*`.

## Review and delivery

Dat reviews and merges PR #35. Supply the checked PDF to Phu in this conversation for the group review at **16:00 on 9 December (Asia/Ho_Chi_Minh)**. Phu sends it to the group. Registered T6 and author/interest/licensing sign-off remain open; the final release/submission is still a team gate. No PR merge into main or group message is sent by this handoff.
