# Measurements and design

| Design | Assigned episodes | Measurement profile |
| --- | ---: | --- |
| Recovery matrix | 2,880 | Payment, post-computation journal and received response |
| Fanout stress | 180 | Same endpoint, separate concurrency strata |
| Integration controls | 104 | Calibration and integration checks |
| Paid counter | 200 | Independent completed-output witness and service journal |
| Durable baseline | 320 | Paired B2 and B3 configurations |
| Runtime stopping | 480 | Paired AI and AI_STOP controllers |
| Component study | 160 | Process termination at observed service barriers |

`results/inventory/purchase_episodes.csv` contains all 4,164 purchase episodes. `transaction_inventory.csv` contains the 12,586 unique signed transaction hashes, with contiguous study-wallet nonces 875 through 13,460. `component_episodes.csv` contains the separate 160 component episodes. `design_inventory.csv` provides the denominators.

## Endpoints

- P: successful payments decoded from actual EVM receipts and token transfer events.
- S: completed computations recorded by the synchronous service execution journal.
- D: valid responses received by the client and checked against the independently reconstructed source profile.
- W: completed outputs observed and validated by the independent Python witness in the instrumented designs.
- U: unresolved signed transactions at classification.
- Buyer success: U = 0, P = 1 and D >= 1.
- Journal success: buyer success and S = 1.
- Witness success: buyer success and W = 1, where W is measured.

Measurement profiles remain explicit. An empty W field in the recovery matrix indicates that this design used the service journal. Missing durations remain empty. The collector's `correct` field denotes journal success. Overlapping failure flags are retained alongside exclusive outcome-state tables.

## Units and identity

USDC amounts use six decimal places; WETH amounts use eighteen. Amount and gas-cost fields are integers in base units. Gas cost in wei is receipt gas used multiplied by effective gas price, including reverted transactions. Gross recycled principal and excess successful debits are distinct from final balances. WETH payments use wrapped Sepolia ETH.

Episode IDs, configuration, controller, asset, price, condition, block index and repetition identify the assigned case. Transaction hashes and block hashes are public Ethereum identifiers. `recorded_utc` is the collector's recorded classification timestamp; it is not substituted for a request-start timestamp. Original CSV schemas are retained in `data/recovery/schema.json` and `dictionary.json`.

Excel workbooks contain the same observations and derived tables as the CSV files. CSV is the canonical input for numerical comparisons. Nested request, response and receipt records are retained in the raw journals and ledger evidence.
