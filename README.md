# InfraQ

[Open InfraQ](https://wolfeusmishra.github.io/InfraQ/) in a browser. Use Save XML to keep a project and Open XML to resume editing. Download PDF from the assessment or designer for sharing. The public workspace runs in memory and closes with the tab. Raw usage history is reduced to summary figures during assessment. The browser loads Pyodide from jsDelivr.

**Data centre design and infrastructure assessment by Wolfeus LakeHouse.**

InfraQ is a Python-first infrastructure planning platform. The v1.0 prototype provides a responsive web dashboard, editable requirements, transparent sizing calculations, a preliminary architecture, an infrastructure readiness score, a budget estimate, and an upgrade checklist.

[Track the v1.0 release checklist](RELEASE_CHECKLIST.md)

**Proprietary software · All rights reserved.** Authorized users may use InfraQ free of charge under the [proprietary license](LICENSE). The source is public under the proprietary license. Keep private designs and internal builds in restricted storage. See the [project instructions](AGENTS.md) for distribution rules.

## Open InfraQ

[User handbook](handbook.html) · [Create an InfraQ Codespace](https://github.com/codespaces/new?repo=1509253043)

Sign in to GitHub and create a Codespace on the main branch. The dev container starts the Python server and forwards port 8080 privately. Open **InfraQ** in the Ports panel. If the server needs a manual start, run `bash .devcontainer/start.sh` in the Codespace terminal.

Select a project type and workload to start an assessment. Brand-new projects can open the designer. Designs are stored in your Codespace workspace.

## Engineering assumptions

The initial Wolfeus Lakehouse AI package uses deterministic engineering rules. It assumes 32 cores and 256 GB RAM per physical host, 3:1 vCPU overcommit, 75% target utilization and one spare host. The default 10% data increase is applied once over 12 months. Usable storage is sized at 80% utilization. Network and backup recommendations are preliminary. AI model memory currently estimates only FP16 weight storage. Costs are illustrative USD planning allowances. RTO/RPO are customer objectives and require recovery testing.

The current score covers compute, storage, network, host resilience and backup presence. It is not a certified standard or validated SLA.

## Roadmap

- v0.2 (implemented): editable floor plans, rack elevations, equipment placement and device connections
- v0.3: workload-based intake and score weights, new-build-only designer, illustrative hardware and GPU profiles, generic connection compatibility, currency estimates
- v0.4: proposed-design scoring, RAID-aware storage sizing, network sizing, VM placement and generic licensing units
- v0.5: storage architecture and capacity input modes, drive-media catalog, backup repository sizing, recovery and security assessment
- v0.6: saved-layout scoring, cost estimates, PDF reports and bill of materials

- v0.7: industry benchmarks, editable scoring weights and budget-constrained recommendations

- v0.8: storage capacity forecasting with chronological validation and a 10% default

- v0.9: resource forecasting, handbook and redesigned reports
- v1.0: inventory-based action checklist and score projections

## Architecture

- `app.py`: Python web server and dashboard rendering
- `infraq/engine.py`: independent sizing and scoring code
- `style.css`: responsive dashboard styling
- `infraq/designer.py`: persistent floor, rack, device and connection model
- `infraq/designer_view.py`: Python-rendered visual designer
- `designer.css`, `designer.js`: designer presentation and native drag-and-drop

Developed by Wolfeus LakeHouse.

## v0.3 assumptions
Workload profiles use vendor-neutral CPU, RAM, network and price targets. Existing infrastructure uses declared capacity and workload-specific weights. New builds are scored against their workload plan. The editor shows target counts alongside actual equipment counts. GPU memory estimates use planning multipliers (2.5 GB per billion parameters for inference, 16 GB for training) and 80% usable capacity, not benchmarked GPU performance. Currency allowances use the dated ECB snapshot below; enter the budget in the selected currency. Generic interface rules reject obvious mismatches; port-level and vendor-specific compatibility remain future work. Existing v0.2 layouts remain locally in the original design file; new-build layouts use a separate file.

## v0.4 assessment
New-build scores use the proposed configuration against workload targets with a 10% affordability component. Select available drive capacities as comma-separated TB values; each option uses equal-sized drives within a group. RAID 0/1/5/6/10 are sized with up to 12 active drives per group (RAID 1 uses two, RAID 10 uses an even number), one dedicated hot spare per redundant group, and an 80% usable-capacity target. The recommended drive option minimizes illustrative raw-capacity and per-drive allowances; controller limits, performance and formatted capacity require validation. VM placement uses an integral per-host capacity and a spare host. Licensing supports generic per-core, per-host and per-VM quantities; actual vendor terms and fees are out of scope. Networking provides host link, switch and interface planning estimates, without measured latency.
Currency reference snapshot: [ECB, 23 December 2026](https://www.ecb.europa.eu/stats/policy_and_exchange_rates/euro_reference_exchange_rates/html/index.en.html). EUR 1 = USD 1.0678, GBP 0.83670, INR 99.1450. Rates are a dated snapshot; equipment estimates remain illustrative.

## v0.5 storage and recovery
Choose workload sizing, available drive capacities, minimum total raw capacity (including hot spares), or minimum usable capacity. Media options include enterprise NVMe, SAS/SATA SSDs, NL-SAS/SATA 7.2K HDDs and legacy 10K/15K SAS HDDs, with manufacturer sources in the hardware catalog. Dedicated array, all-NVMe, hybrid (separate matching SAS or SATA flash/HDD pools), and internal server-local layouts are supported. Individual groups use equal-size, matching-media drives. NVMe cannot be paired with NL-SAS in the hybrid layout; platform-specific separate controllers and form factors require validation. Internal sizing uses equal per-host layouts and enforces available bays; aggregate local usable capacity does not imply shared storage or replicated data.
Raw target is treated as a minimum before overhead; workload capacity shortfalls affect the score. Hybrid sizing uses the selected flash percentage with separate RAID groups and hot spares. Backup capacity assumes a full copy plus daily increments over the retention window, 20% free capacity and an optional second offsite copy. Restore throughput is an estimated transfer lower bound; application restart and recovery orchestration require testing. Recovery and declared security controls contribute 10% each to the overall score. Unverified controls default to no/unknown. See [CISA StopRansomware guide](https://www.cisa.gov/sites/default/files/2025-03/StopRansomware-Guide%20508.pdf).

## Run in GitHub Codespaces

Open this repository on GitHub, select **Code → Codespaces**, and create a codespace on the main branch. The dev container starts the Python server and forwards port 8080 privately. Open the forwarded InfraQ port from the browser. Computation and project files are hosted in the codespace.

The migrated-designs directory preserves the two prior locally saved layouts. Startup copies them into .infraq only if missing. Runtime edits are persisted on the codespace volume; commit or export them before deleting a codespace. Codespaces stop after inactivity and consume included compute/storage usage; restart the codespace to resume.


## v0.6 layout assessment

The assessor shows the workload plan. For a new build, open the designer to see the saved layout score and costs after each edit. Declare usable TB on storage arrays or on compute servers for internal storage. Older devices default to zero declared TB. Network coverage checks the two fastest links to distinct Ethernet switches per server. Backup requires an appliance connected to a network switch. GPU and server counts use the selected planning profiles. Security and recovery controls remain self-declared.

The designer PDF includes the physical inventory, floor diagrams, rack elevations and connections. The assessment PDF covers the workload plan. Layout pricing uses planning allowances for the chosen hardware, storage per usable TB, racks and links. The PDF uses standard Western fonts with INR currency text. The design remains in the Codespace volume until exported or committed.

## v0.7 benchmarks and budget planning

Industry profiles are illustrative planning assumptions, not compliance standards. Each compares full restore time, backup frequency, uplink speed, offsite and isolated backup, and declared security controls. General business is a reference comparison. Sector profiles also raise the network target where applicable and emphasize two priority categories. Blank scoring fields retain profile defaults. Enter relative points from 0 to 100. Active weights are normalized and shared by the assessment, designer and PDF.

Existing upgrades compare combinations of complete storage, network, backup and GPU packages with affordable compute-host counts. The highest rounded score wins, with lower spend breaking ties. New builds compare workload-sized configurations that retain capacity minimums and include redundancy and backup. Costs exclude vendor licensing and security implementation fees. A high score never certifies recovery or regulatory compliance.

## v0.8 Wolfeus Lakehouse AI

Paste 36–240 consecutive monthly snapshots of used storage as YYYY-MM,used_tb under the forecast section. The latest reading replaces current usage. InfraQ fits an ordinary least-squares trend on the most recent 12 observations and projects 12 months ahead. The slope is anchored to the last reading and floored at zero. The model is refitted for each historical forecast using only data available at that point. Up to 12 rolling origins compare mean absolute percentage error with fixed 10% growth. The model must outperform the baseline to be selected. Raw readings are submitted in a POST body and discarded after calculation. Without history, the user can override the 10% default.

### Data selection and evaluation

The preferred dataset is the customer's own monthly used capacity for a consistent pool. The [WLCG storage accounting reports](https://wlcg.web.cern.ch/collaboration/reporting/accounting) are a potential second source for site-level disk and tape comparisons. The [MIT Supercloud dataset](https://github.com/MIT-AI-Accelerator/MIT-Supercloud-Dataset) provides CPU, GPU and I/O traces for later workload research. I/O activity alone cannot establish occupied storage.

The repository includes annual retained file volumes from [Wikimedia Commons, CC0](https://commons.wikimedia.org/wiki/Data:Files_and_data_on_Wikimedia_Commons_per_year.tab), retrieved from the 5 December 2026 table. The incomplete 2026 row is excluded. Cumulative retained bytes are a logical archive proxy, reconstructed from a later snapshot, so deletion history and physical replication are absent. Run `python3 -m infraq.benchmark_forecast` to evaluate the same regression with five annual observations per fit and one-year holdouts. This benchmark does not supply customer model coefficients.

## v0.9 measured workload sizing

The optional hourly CSV accepts 72–336 UTC readings of aggregate peak CPU cores, RAM GB, GPU equivalents and VRAM GB. Each resource gets its own least-squares model with a 24-hour lag, compared with a previous-day baseline on the last 24 hours. The selected forecast cannot reduce the observed peak. Server recommendations minimize catalog fleet cost subject to VM placement, utilization and a spare host. GPU sizing uses aggregate demand, the chosen hardware and the model memory estimate. The same sizing feeds scoring, budget options, the designer and the redesigned PDF.

[MIT Supercloud](https://github.com/MIT-AI-Accelerator/MIT-Supercloud-Dataset) and [Alibaba model serving](https://github.com/alibaba/clusterdata/blob/master/cluster-trace-v2026-maas/docs/schema.md) are research candidates. Models fit the user's history per assessment. The public datasets are not bundled or used as production coefficients.

## v1.0 inventory checklist

For an existing fleet, enter the common per-host core and RAM specifications. A zero uses the recommended profile for that property. The designer accepts individual server values. Reference-host equivalents are limited by the lowest of CPU, RAM and VM fit ratios, capped at one per host. Each action shows the current state, target, estimated cost and independent score change where calculable. Projections are not additive. Costs use planning allowances; unknown costs require a quote. A new-build checklist compares the proposal with its workload target. The full build estimate remains separate from corrective costs.
