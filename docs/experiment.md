# Experiment infrastructure

The retained collection used Ethereum Sepolia (chain ID 11155111), canonical test USDC and WETH, x402 packages 2.32.0, ethers 6.17.0, Express 5.3.0 and Solidity 0.8.39. Exact transitive Node dependencies are in `experiment/package-lock.json`.

The study wallet, merchant treasury, canonical assets and network are recorded in `experiment/src/common.mjs`, `experiment/network-config.json` and the approved run plans. The treasury contract source and compiler artifact are included. Transfer destinations and amounts can be checked directly from retained transaction calldata and receipts.

The local AI controller used Qwen/Qwen3-4B-GGUF, revision `bc640142c66e1fdd12af0bd68f40445458f3869b`, file `Qwen3-4B-Q4_K_M.gguf`, SHA-256 `7485fe6f11af29433bc51cab58009521f205840f5b4ae3a32fa7f92e8534fdf5`. The recorded Ollama runtime version is 0.34.4. Model metadata, decoding parameters and a portable Modelfile are included. Logged model requests and responses are retained with the observations.

To prepare the same model, obtain the pinned GGUF from its Hugging Face revision, verify the checksum, place it beside `experiment/Modelfile`, and create the model as `payonce-qwen3-4b-pinned`. The bridge expects Ollama on `127.0.0.1:11435`. It uses temperature 0.4, context 4096, output limit 160 and eight threads, with recorded per-request seeds.

`experiment/src/api.mjs`, `facilitator.mjs`, `run-live.mjs`, `budget.mjs`, `oracle.mjs`, `payment-proof.mjs` and `receipt-proof.mjs` contain the paid service, payment flow, controller, guarded signing and settlement checks. `conventional-recovery.mjs` implements B3. `scripts/witness.py` independently reconstructs and validates service output. `component-study.mjs` injects process termination at witness barriers. `followup-design.mjs` and the retained approved plans define the instrumented allocations; `design.mjs` and `experiment/recovery` retain the recovery implementation.

The historical approved plans identify the exact collected schedules and bounds. New live collection requires a new wallet, newly generated authorizations, a current plan, test funds and current fee checks. The publication's reproduction command is offline and does not sign or broadcast transactions. Credentials and model binaries are not distributed.

Public RPC observations, retained receipt proofs, source profiles, authorizations, signatures, service outputs and fault events support independent auditing of the actual study executions. Dataset reproduction uses the retained observations; live execution is a separate experiment.
