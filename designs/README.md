# Wish2Care Staging EDA archives

This directory contains the verified disposable Staging archive used as the source for the approved formal project. `Board1` contains the Case 1 baseline and Case 2 water-sensor incremental result; `Board2` contains Case 3 door and panic result. Run `python -m eda_adapter.run_e2e_suite --run-eda --archive-project-dir designs/staging/care_node_mini_e2e --output artifacts/eda_boundary_probe/022-n1-verified-staging` to refresh the Staging evidence after a real local EDA pass.

The formal `designs/care_node_mini/CareNode-Mini.eprj3` project was promoted after human gate A approval. Review the promotion report and recorded format-validation summary before making any downstream manufacturing decision.
