# PayOnceBench

PayOnceBench measures payment retries and service delivery for paid HTTP APIs using x402 on Ethereum Sepolia. The study compares payment recovery configurations, a durable idempotency baseline, fixed controllers and a locally executed Qwen3-4B controller. It includes real process exits, interrupted connections, concurrent requests and runtime stopping after a validated response.

The artifact contains 4,164 assigned purchase episodes, 160 component episodes and 12,586 signed Sepolia transactions. Collection records span 29 November to 12 December 2026. Each design has its own allocation, measurement profile and analysis. The data retain failed attempts, interruptions and missing measurements.

## Download

Clone this repository, then download the assets from the [verified-data release](https://github.com/Pillar-5/PayOnceBench/releases/tag/v1.0.0). Run these commands from the repository directory:

```powershell
gh release download v1.0.0 --repo Pillar-5/PayOnceBench --dir downloads
python scripts/extract_evidence.py downloads
```

The extraction script checks each archive's SHA-256 and every extracted evidence file. The receipt archives contain public block data and need at least 9 GB of free space for both downloads and extracted records.

## Reproduce the analysis

Use Python 3.13.15 and the pinned environment:

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements-lock.txt
.venv\Scripts\python scripts/reproduce.py
```

On Linux or macOS, use `.venv/bin/python` in place of `.venv\Scripts\python`. In Visual Studio, select the same environment and run `scripts/reproduce.py` with the repository as the working directory.

Outputs are written to `reproduced/`, including CSV tables, Excel workbooks, PDF and PNG figures, and verification reports. The runner compares every regenerated CSV table and derived Excel workbook with `results/`. A separate `scripts/verify_reproduction.py` entry point can repeat these comparisons without rerunning the analysis. Workbook comparisons use cell values because XLSX container timestamps can differ.

## Verify blockchain evidence

Use Node.js 24.14.1:

```powershell
cd experiment
npm ci --ignore-scripts
cd ..
node analysis/replay-receipts.mjs data/recovery reproduced/recovery-receipts
node analysis/replay-receipts.mjs data/instrumented reproduced/instrumented-receipts
node analysis/verify-authorizations.mjs data/instrumented reproduced/authorizations.json
```

The receipt checker rebuilds Ethereum receipt tries from retained block receipts, checks their roots against retained headers, and matches study transactions and logs. The supplied verification reports cover 9,386 blocks, 1,221,291 receipts and 3,749,187 logs. These checks authenticate consistency with retained headers; retained finality checkpoints are recorded network observations.

## Contents

| Directory | Contents |
| --- | --- |
| `data/recovery` | Recovery matrix, calibration and fanout observations, Excel and checksummed raw analysis inputs |
| `data/instrumented` | Payment episodes, authorizations, source profiles, service and controller journals, witness database |
| `data/component` | Controlled process-termination episodes and independent witness records |
| `experiment` | Payment client, facilitator, paid API, oracle, contracts, model metadata and dependency lock |
| `analysis` | Python analyses, figures and independent verification code |
| `results` | Reference tables, figures and Excel workbooks |
| `verification` | Receipt replay and accounting reports |
| `docs` | Measurement definitions, analysis methods and publication provenance |

The public records preserve scientific measurements. Host path prefixes are replaced in the few records that contain them, with source and public checksums in `docs/publication-transformations.json`. Receipt-proof bytes are preserved. The manuscript is maintained separately.

Repeating the analysis of these retained inputs reproduces the reported tables. A new live Sepolia execution produces new timestamps, hashes, block conditions, model timings and potentially different outcomes. See [the experiment guide](docs/experiment.md) for the recorded infrastructure and collection entry points.
