# Phu SCFF27 working package

Prepared 24 December 2026 for P-35 through P-42. Reviewer: Le Thien Dat. This is the real-data paper workstream, separate from the 15-page course report.

## Ready now

- `scripts/scff27_style.py`: shared figure fonts, dimensions, colours, markers and export. Existing course figure code is unchanged.
- `scripts/paper/scff_p35_style_demo.py`: real-input inventory demo; `python scripts/paper/scff_p35_style_demo.py`.
- `overleaf/main.tex` and `llncs.cls`: a compiling working outline, named section owners, real-data framing drafts and numbered references. `draftnotestrue` shows owner notes; set false only after filling the missing sections and checking that none disappears silently.
- `WRITING_TEMPLATES.md`: Method paragraph, Results subsection, caption, sample data-card row.
- `P35_PAGE_BUDGET.csv`: original body budgets total 10 pages before abstract or references. Proposed replacement reserves 0.5 front matter and 1.5 references, leaving 8.0 for sections. This is a proposal for Dat, not a silent plan change.
- `P36_FIX_LOG.md` and the 73-row pending annotation sheet. **0/73 visually verified**, with blank final years and residues. P-36 is blocked by source access.
- `TASK_STATUS.csv`: remaining gate conditions for all eight assigned tasks. No task has been marked Done on behalf of its reviewer.

## Overleaf and formatting

The SCFF27 project uses the source in `overleaf/main.tex`. The course report is maintained separately.

The official SCFF27 call for papers says 8--12 pages and publication in Springer Lecture Notes in Networks and Systems: https://scff.vsb.cz/export/sites/scff/.content/galerie-souboru/SCFF27/Call-for-papers_SCFF27.pdf . The team's 10-page target is retained. The current LNCS class is a working layout inherited from the course, **not certification that the final LNNS author kit has been supplied**. Confirm the final conference class and bibliography style before P-41.

## What still needs other inputs

P-35 needs Dat's review and one use by each member. P-36 needs an organization-approved supplement. P-37 needs the remaining primary-literature audit. P-39 needs all three data cards. P-40/P-41 require reviewed experiment outputs. P-42 requires the merged draft and peer-review assignment.

Do not import the course's simulated-data performance into this draft. Do not call the 37 rejected projects fraud. P-36 annotations must be joined to original rows; `--extra` in the current E1 script appends records and must not be used for this join.

## Git-first update from Bao and Nhi

See `SOURCE_AUDIT.md` and `TEAM_HANDOFFS.md`. Dat's PR55 review has been applied to the framing draft (four incident rows, Ronin in limits). Nhi's Q2a message is recorded, but the named branch/card are not yet available on the inspected remote. Proposed Phu IDs are D34 and R94--R96, leaving D33/R87--R93 to Nhi.
