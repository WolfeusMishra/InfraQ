# InfraQ

**Data centre design and infrastructure assessment by Wolfeus LakeHouse.**

InfraQ is a Python-first infrastructure planning platform. The v0.3 prototype provides a responsive web dashboard, editable requirements, transparent sizing calculations, a preliminary architecture, an infrastructure readiness score, a budget estimate, and an upgrade checklist.

## Run locally

Python 3.9 or later. No third-party dependencies for this release.

```bash
python3 app.py
```

Open http://127.0.0.1:8080 in your browser. The example assessment is editable. Begin with the project intake, and select a brand-new data centre to open Designer and build a floor plan, arrange racks, install equipment at available rack units and connect devices. The design is saved locally to the ignored .infraq/design.json file.

## Engineering assumptions

The initial Wolfeus Lakehouse AI package uses deterministic engineering rules. It assumes 32 cores and 256 GB RAM per physical host, 3:1 vCPU overcommit, 75% target utilization and one spare host. The default 110% data increase is applied once over the planning period. Usable storage is sized at 80% utilization. Network and backup recommendations are preliminary. AI model memory currently estimates only FP16 weight storage. Costs are illustrative USD planning allowances. RTO/RPO are customer objectives and require recovery testing.

The current score covers compute, storage, network, host resilience and backup presence. It is not a certified standard or validated SLA.

## Roadmap

- v0.2 (implemented): editable floor plans, rack elevations, equipment placement and device connections
- v0.3: workload-based intake and score weights, new-build-only designer, illustrative hardware and GPU profiles, generic connection compatibility, currency estimates
- v0.4: GPU sizing, workload benchmarking and capacity forecasting
- v0.5: cost optimization, licensing, security and recovery assessments
- v0.6: PDF architecture reports and bill of materials

## Architecture

- `app.py`: Python web server and dashboard rendering
- `infraq/engine.py`: independent sizing and scoring code
- `style.css`: responsive dashboard styling
- `infraq/designer.py`: persistent floor, rack, device and connection model
- `infraq/designer_view.py`: Python-rendered visual designer
- `designer.css`, `designer.js`: designer presentation and native drag-and-drop

Developed by Wolfeus LakeHouse.

## v0.3 assumptions
Workload profiles use vendor-neutral CPU, RAM, network and price targets. Existing infrastructure uses declared capacity and workload-specific weights. A new build is unscored until inventory is validated. The editor shows target counts alongside actual equipment counts. GPU memory estimates use planning multipliers (2.5 GB per billion parameters for inference, 16 GB for training) and 80% usable capacity, not benchmarked GPU performance. Currency allowances use fixed illustrative rates (1 USD = 0.92 EUR, 0.79 GBP, 84 INR); enter the budget in the selected currency. Generic interface rules reject obvious mismatches; port-level and vendor-specific compatibility remain future work. Existing v0.2 layouts remain locally in the original design file; new-build layouts use a separate file.
