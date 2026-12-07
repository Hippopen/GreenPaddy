# Demo evidence (fictional)

`water_log_demo.csv` is an invented alternate wetting and drying (AWD) water log for the first demo plot in
`configs/demo_fields.yaml` (commune 99999 does not exist), 2026 early season. Water level is in cm
relative to the soil surface (negative = below). It is not field data and is not used in any experiment.

`scripts/sepolia_flow.py` submits its SHA-256 as the report's evidence hash. Only the hash goes on-chain.
Git keeps this file byte for byte (`.gitattributes`: `-text`), so the hash is the same on every machine:

```powershell
Get-FileHash docs\week5\demo\water_log_demo.csv -Algorithm SHA256
```
