# Analysis

The Python analyses operate on retained observations. They validate episode membership, payment terms, transfer events, independently reconstructed service bodies, action linkage and exact gas and principal accounting before exporting results.

`analysis/recovery.py` reconstructs the recovery matrix, matched comparisons, exclusive payment/service/delivery states, fault exposure, operational strata, gas, controller paths, latency and fanout stress summaries. Its separate checker validates critical membership, endpoint and accounting calculations. The public entry point omits hypothetical workload weighting and editorial reports from the working analysis; the 49 principal observed-data tables reproduce the verified reference exactly.

`analysis/instrumented.py` validates the witness database and independently reconstructed source profiles, verifies actual EVM payment evidence, and analyzes counter validity, the durable baseline and runtime stopping. `analysis/paired_work.py` exports complete-pair controller-work and duration summaries, including assigned, observed and missing pair counts. `analysis/inventory.py` reconciles designs and the complete transaction inventory.

Fractions use their assigned denominators. Wilson intervals are conditional binomial diagnostics. Paired binary comparisons use exact McNemar tests with Holm adjustment within the named comparison family. Five block differences and leave-one-block-out summaries describe block sensitivity. Sign-flip columns retained in recovery reference tables are algebraic sensitivity diagnostics under an additional sign-exchangeability assumption. Shared infrastructure and repeated source blocks are recorded features of the design.

Component and payment designs are analyzed separately. Integration and stress cases remain separate from the main recovery denominator. Missing latency observations are counted and retained; paired duration summaries use observed complete pairs. All time, gas and token units are explicit in exported column names.

The dated collection protocol is retained with the experiment source. The analytical scripts document the calculations applied to the recorded data. Publication does not change the dates or status of the original specifications.

`analysis/submission_checks.py` exports the eight-condition buyer-facing comparison and a paired sensitivity for the one recorded signature-verification-error case. The full 80-pair fixed-policy baseline comparison remains in the main results. The sensitivity removes the same workload pair from both designs and retains 79 pairs. It is an exploratory check of that recorded case. The source rows, error-response count and input hashes are retained with its CSV/Excel outputs.
