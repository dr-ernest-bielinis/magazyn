# Data

Put the M5 files here, or anywhere below or next to the project folder. Both
forms work: the archive `m5-forecasting-accuracy.zip`, or a folder with its
CSV files (`calendar.csv`, `sales_train_evaluation.csv`, `sell_prices.csv`).

Source: Zenodo record 12636070, "M5 Forecasting Accuracy dataset" (48 MB, CC BY 4.0)
https://zenodo.org/records/12636070

    md5 of the archive  86f57416a314197f40a17cc6fc60cbb4

`magazyn plan` finds the files by itself and writes the SHA-256 fingerprint of
each of the three files into `results/plan.json`; the app lists them behind
the "?" of the step "Data" in the view "Accuracy and method". `magazyn check`
verifies the checksum of the archive.

The data files are not committed to the repository.
