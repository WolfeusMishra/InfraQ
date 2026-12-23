# InfraQ

**Data centre design and infrastructure assessment by Wolfeus LakeHouse.**

InfraQ is a Python-first infrastructure planning platform. The initial v0.1 prototype provides a responsive web dashboard, editable requirements, transparent sizing calculations, a preliminary architecture, an infrastructure readiness score, a budget estimate, and an upgrade checklist.

## Run locally

Python 3.9 or later. No third-party dependencies for this release.

```bash
python3 app.py
```

Open http://127.0.0.1:8080 in your browser. The example assessment is editable.

## Engineering assumptions

The initial Wolfeus Lakehouse AI package uses deterministic engineering rules. It assumes 32 cores and 256 GB RAM per physical host, 3:1 vCPU overcommit, 75% target utilization and one spare host. The default 110% data increase is applied once over the planning period. Usable storage is sized at 80% utilization. Network and backup recommendations are preliminary. AI model memory currently estimates only FP16 weight storage. Costs are illustrative USD planning allowances. RTO/RPO are customer objectives and require recovery testing.

The current score covers compute, storage, network, host resilience and backup presence. It is not a certified standard or validated SLA.

## Roadmap

- v0.2: interactive rack and floor layouts, hardware catalog and connectivity
- v0.3: VM placement, configurable assessment weights and industry profiles
- v0.4: GPU sizing, workload benchmarking and capacity forecasting
- v0.5: cost optimization, licensing, security and recovery assessments
- v0.6: PDF architecture reports and bill of materials

## Architecture

- `app.py`: Python web server and dashboard rendering
- `infraq/engine.py`: independent sizing and scoring code
- `style.css`: responsive dashboard styling

Developed by Wolfeus LakeHouse.
