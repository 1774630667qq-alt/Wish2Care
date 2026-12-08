# Wish2Care Staging EDA archives

This directory is reserved for a verified disposable Staging archive. `Board1` contains the Case 1 baseline and Case 2 water-sensor incremental result; `Board2` contains Case 3 door and panic result. Run `python -m eda_adapter.run_e2e_suite --run-eda --archive-project-dir designs/staging/care_node_mini_e2e --output artifacts/eda_boundary_probe/022-n1-verified-staging` to refresh it after a real local EDA pass.

The formal `designs/care_node_mini/CareNode-Mini.eprj3` path remains behind the human gate. Open the archived `.eprj3` only in a disposable or copied workspace, then review the recorded format-validation summary before any promotion.
