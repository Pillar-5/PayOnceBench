# PayOnceBench instrumented designs: protocol dated 11 December 2026

The counter, durable-baseline and stopping designs use actual Ethereum Sepolia payments and independently witnessed service outputs. The dated task allocations and transaction bounds are retained in the approved plans.

## Questions and endpoints

1. **Counter validity:** compare legacy post-computation journal entries (S) with completed outputs observed and independently checked by a separate Python witness (W), under real process termination at defined boundaries. Witness events distinguish admitted starts, completed outputs, durable result visibility and journal visibility. The witness verifies actual output against a separate Python reconstruction of the independent provider's real block/receipts. This validates observed completions at controlled barriers, not every possible unobservable CPU operation or hardware failure.
2. **Competent baseline:** compare B2 with B3, a conventional durable idempotency/result-cache implementation. B3 reserves the stable intent, binds buyer/service/parameters/payment terms, retains the first authorization, serializes requests, persists results and recovers from its own recorded transaction or ordinary public token logs plus exact authorization-nonce/calldata validation. It never calls the broker's privileged transaction lookup. All variants still use the same guarded signer for broadcasts.
3. **Stopping rule:** compare the unchanged AI policy with the same prompt/model/decoding/action budget plus runtime termination immediately after a validated response. Initial assigned concurrent requests remain unchanged and in-flight work is drained. The intervention does not fabricate a finish decision or cancel already submitted payments. It does not improve prompts or increase the budget simultaneously.

Report buyer-facing success (resolved payments=1 and valid deliveries>=1), logged strict success (add S=1), witnessed-completion success (add W=1), all overlapping failure flags, payment multiplicity, exact excess principal/gas, action/inference counts, observation horizons and event-specific latency. W is an external observed-output count, not a proof of distributed exactly-once side effects. All assigned cases remain in the denominator; missing/unknown evidence stays missing. Reached-only results are descriptive sensitivities.

## Allocation and sample justification

The component-only measurement cohort uses four configurations (B0/B1/B2/B3), four boundaries (normal; after computation/before result stage; after result stage/before journal; after journal/before settlement), five real historical block inputs and two repetitions: **160 actual component episodes**. These execute the same shared service function, real SQLite/filesystem operations and real process kills/restarts. They contain no payment requests or EVM settlement observations and are never reported as onchain episodes.

The paid counter cohort adds the original after-settlement API crash as an anchor: four configurations × two assets × five boundaries × five blocks = **200 episodes**, fixed controller.

The paid baseline cohort has B2/B3 × fixed/AI × two assets × eight original conditions × five blocks = **320 episodes**, 80 per configuration/controller arm.

The paid stopping cohort has B0/B1/B2 × original AI/stopping AI × two assets × eight original conditions × five blocks = **480 episodes**, 80 per configuration/policy arm.

Eight separate deterministic normal-operation integration cases (four configurations × two assets) precede the paid main extension and are excluded from its contrasts. Total paid targets: **1,000 main plus eight integration episodes**. No outcome-based sample extension, successful-only replacement or early stopping for significance is allowed. Counts follow balanced mechanism/fault coverage across five blocks within the time available before 14 December; they are not a rare-failure power claim. Five shared-host blocks are not independent deployments. Eighty cases per arm cannot establish production reliability or equivalence.

Amounts are fixed at the original default quote: 1 test USDC and 0.0001 test WETH. Amount is held constant to isolate mechanism changes and limit collection time; the original three-price data remain a separate source of amount coverage. Token amounts are not exchange-rate matched. Recycle principal after each isolated episode, verify returns independently and record maintenance separately.

## Instrument and faults

The service's computation/result/journal order is preserved in a shared function used by both component tests and paid APIs. The external Python witness records each stage durably before acknowledging it. At an assigned boundary it terminates only the registered child PID while the child is blocked waiting for acknowledgment. A durable once-per-episode fault marker prevents repeated injection on recovery. The witness verifies committed results and journal entries through independent reads where those stages exist. B0/B1 have no result store; their result-stage checkpoint is explicitly non-persisting.

For the legacy after-settlement anchor, kill occurs only after real settlement and merchant transaction-state update. All RPC/socket faults and concurrent workloads remain actual interventions. No receipt, chain verdict, settlement success or model output is mocked. Instrumentation adds latency and may affect races; all new paid variants use it and results are not silently merged with uninstrumented old timings.

## Randomization, model and analysis

Freeze the full schedule, source hashes, contract destinations, dependency lock, model digest/options, witness and analysis before paid main collection. Randomize within each of five blocks using a recorded seed. Paired variants share block, asset, condition and task-derived model seed key, but have different intent IDs and authorization nonces. Use the actual pinned Qwen3-4B Q4_K_M/Ollama 0.34.4 environment and original eight-decision prompt/options. No failed model choice is replaced with a scripted success.

For counter validity, publish paired S/W counts and the full classification matrix by configuration and boundary, with raw observer/app/kill traces. For B3/B2 and stopping/original, publish paired outcome counts/differences by asset/condition and pooled equal mixture; report each block, missingness, actual exposures and complete decision trajectories. Treat conditional episode-level diagnostics as exploratory, not independent deployment inference. Separate diagnostic families by question/endpoint and use Holm within each declared family if p-values are reported; do not assert equivalence without a margin. Report descriptive ranges across blocks rather than unverified population precision.

## Execution guards and completion

Only canonical USDC, WETH, Permit2/proxy and the existing verified owner-only study treasury are allowed. Native value is permitted only for bounded WETH wrapping. Revoke the new allowance and unwrap at most the newly wrapped capital, preserving pre-existing WETH. Log signed bytes/hash/nonce before submission. Never sign a replacement transaction merely because an RPC reply is missing. Stop for unresolved nonce, scope, unknown receipt, fee ceiling or integrity failures; retain partial data and reconcile exact hashes. Bounded read retries may continue without changing source or outcome definitions. No adaptive source patching during frozen main collection.

Finalization requires independent actual receipts/canonical finality, exact transfer/authorization checks, witness reconciliation, treasury/capital accounting and input/output hashes. Export separate raw journals, CSV/Excel datasets, Python scripts/figures and claim-linked paper materials. No target count, expected result or proposed cost is an observed result. Paper integration before the deadline depends on verified completion; unfinished cells remain explicitly incomplete.
