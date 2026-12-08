# CareNode-Mini Staging archive

This disposable archive was produced by the real local EDA run recorded in `artifacts/eda_boundary_probe/022-n1-verified-staging/e2e-report.json`.

- `Board1` and `PCB1` contain the Case 1 night-care baseline and the Case 2 water-sensor incremental result. The Case 2 netlist check includes `U1:12=WATER_SENSE` and `lockedDelta=0`.
- `Board2` and `PCB2` contain the Case 3 door-contact and panic-button result.
- The four archived `.esch2` and `.epcb2` files passed the audited `format validate --lenient true` command. The raw validation summary is in the E2E report.
- The formal `designs/care_node_mini/CareNode-Mini.eprj3` project was promoted from this audited archive after human gate A approval. This archive remains the immutable EDA evidence source.
