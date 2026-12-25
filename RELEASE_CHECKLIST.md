# InfraQ v1.0 release checklist

**Status:** Final release pending. This is the project checklist. The dashboard's upgrade checklist is specific to each customer's assessment.

Work through the open items in order. Check an item when its acceptance test passes and link the supporting test, report or commit beside it. Use synthetic or anonymized inputs for shared examples.

## Verified baseline

The [audited revision](https://github.com/WolfeusMishra/InfraQ/commit/d02f761694abd0d7e9eeb84b13f053130a5740ff) is the starting point. Repeat the checks on the release candidate.

- [x] All 44 repository tests and the [GitHub Actions Python checks](https://github.com/WolfeusMishra/InfraQ/actions/runs/51846711904) passed.
- [x] Exercised 336 combinations of project type, workload, industry and currency, plus 140 RAID, drive family and capacity-mode cases.
- [x] Verified new-build designer access, upgrade access restrictions, assessment and layout PDFs, and forecasting with sample storage and resource histories.
- [x] Reproduced a 100/100 score and an empty action checklist for a fully specified new build and a simulated upgrade. These are planning results.

## 1. Correct scoring and upgrade projections

- [ ] **Fix mixed GPU inventory.** Retain existing nodes and their specifications when adding new ones. Reproduce the 70B inference cluster with one existing node carrying two 24 GB GPUs and two proposed nodes carrying four 80 GB GPUs each. The audit showed +22 points versus +3 when only the existing node count changed. Verify the projected score by rebuilding the actual mixed fleet and checking both GPU count and VRAM.
- [ ] **Recalculate industry fit after layout edits.** In a finance layout with a disconnected backup appliance, connect it to the network and compare the projected delta with the new layout score. The audit showed +24 projected versus +31 recalculated. Include recovery, industry fit and budget effects.
- [ ] **Check the budget optimizer against the same inventory.** For small fleets, compare its result with every affordable combination of supported upgrades. Confirm the highest score wins, ties favor lower cost, and no recommendation exceeds the selected currency budget. Label unpriced work separately.
- [ ] **Test score consistency.** Apply each action independently from the same baseline. Compare the dashboard, designer and PDF with the recalculated score for that scenario. Include custom weights, a zero budget and a case where backup must come first.

## 2. Complete physical server planning

- [ ] **Handle VMs that exceed host capacity.** Test two database VMs requiring 1,024 GB RAM each against 512 GB hosts. Recommend a fitting configuration or flag both VMs as unplaced. With zero usable VM slots, compute and host resilience must both score zero.
- [ ] **Create per-server placement.** List each physical host, assigned VMs, CPU and RAM allocation, remaining capacity and spare status. Verify every VM appears exactly once or is explicitly unplaced. Test uneven allocations, mixed host sizes and the loss of one active host.
- [ ] **Assign server roles.** Map workload and customer type to editable roles for compute, GPU, storage, management and backup where applicable. Show role and placement changes in the designer and PDF. Recalculate core, host and VM license units from the resulting inventory and explain the counting basis.
- [ ] **Verify storage and connectivity.** Exercise internal storage, dedicated arrays, all-NVMe and separate hybrid tiers. Confirm RAID overhead, hot spares, bay limits and failover requirements. Reject NVMe with 7.2K NL-SAS in a hybrid pool. Check the exported connection matrix against saved Ethernet, Fibre Channel and backup links.

## 3. Measure recovery and latency

- [ ] **Fix recovery threshold comparisons.** Compare full-precision transfer time with the RTO before rounding for display. For 44 TB and a four-hour target, 24,444 Mbps must fail and 24,445 Mbps must pass the transfer estimate. Use the same minimum in the dashboard, checklist and PDF.
- [ ] **Add latency measurements.** Accept measured samples for a named path and workload with timestamps and units. Show median and 95th percentile latency against a user-defined target. Test a passing path, a slow path and missing samples. Mark missing measurements as unknown.
- [ ] **Record recovery exercises.** Capture outage time, service restoration time and the last recoverable data timestamp. Compare elapsed recovery and data loss with RTO and RPO separately. Test a drill that passes one objective and misses the other. Show estimates, declared controls and measured results distinctly.
- [ ] **Verify backup requirements.** State when backup is required and why. Test a missing repository, a disconnected appliance and a connected repository with an isolated copy. Confirm the checklist identifies the remaining gaps and the PDF shows the intended backup path.

## 4. Validate Wolfeus Lakehouse AI

- [ ] **Build a reproducible evaluation set.** Document source, permission, units, sampling interval and workload for representative CPU, RAM, GPU and VRAM traces. Include steady, bursty and growing demand. Keep synthetic cases separate from real measurements.
- [ ] **Backtest forecasts.** Reserve later observations for evaluation. Compare each resource with the previous-day baseline and storage with the 10% growth baseline. Report errors, peak underestimates and fallback decisions. Verify the default growth rate when history is absent.
- [ ] **Validate server recommendations.** Replay held-out demand against the recommended fleet and a rules-only comparison. Report capacity shortfalls, spare-host coverage, utilization and cost by workload. Define acceptance thresholds before evaluating and document any unsupported workloads.
- [ ] **Verify the complete input flow.** Submit valid and invalid monthly and hourly histories. Confirm the assessment, budget options, designer and PDF use the same forecast and that raw readings stay out of URLs and saved layouts.

## 5. Prepare and publish the GitHub release

- [ ] **Recheck the original workflows.** From a fresh GitHub Codespace, test new and existing projects, conventional and AI workloads, standalone and clustered GPUs, all four currencies, editable weights and multi-floor layouts. Save, reopen and export a design. Confirm the handbook matches the screens.
- [ ] **Review release contents.** Inspect tracked layouts, datasets and examples for customer information and credentials. Confirm the repository, Codespace ports, build artifacts and GitHub release are private and limited to authorized maintainers. Verify customer-facing assets contain no application source, source maps or development files. Check the proprietary notice and third-party terms. Keep release examples synthetic or approved for distribution.
- [ ] **Make regression tests repeatable.** Add automated coverage for the failures above and the assessment and storage matrices. Run the complete suite and forecast benchmark on the candidate commit. Link the passing GitHub Actions run and record the tested revision.
- [ ] **Prepare release notes.** Document supported workflows, setup, pricing and currency assumptions, model validation results, known limits and upgrade instructions. Verify the PDF layout, page breaks, currency labels and connection diagrams with representative reports.
- [ ] **Publish after sign-off.** Review all open items and document any agreed scope changes. Tag the approved commit as `v1.0.0`, publish the internal release in the private repository and verify the tag and release notes against that commit. Keep GitHub-generated source archives private. Distribute only approved proprietary deliverables to customers.

## Separate milestone

- [ ] **SLM integration.** Define the model's role, data boundaries and evaluation criteria. Test its explanations against the calculated assessment and verify that it cannot silently change scores or sizing. This is a follow-up milestone unless explicitly added to v1.0.
