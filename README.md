# Serverless Mobility Monitor (Academic Cloud Project)

Comprehensive event‑driven, serverless architecture that simulates a municipal Automatic Number Plate Recognition (ANPR) network (50 → 500+ cameras). Built as a cloud computing course project (Reichman University) and polished to demonstrate DevOps / Cloud Engineering competencies beyond the visible code. The repository contains only the Lambda source + tooling; the deployed solution also includes multiple AWS resources (see below) not represented directly as IaC here, signalling clear opportunities for extension.

## 🧭 High-Level Goals
Provide a minimal yet realistic pipeline for:
1. Real‑time ingestion of vehicle observation events
2. Hot metadata lookups (latest state per plate)
3. Historical analytical queries over partitioned raw data
4. Real‑time alerting (plate / color / geo rules) with time‑bounded TTL

## ⚙️ End‑to‑End Data Flow
1. Simulated cameras (scripts) generate JSON events + (referenced) snapshots.
2. Events land in an S3 raw bucket under partitioned keys: `year=YYYY/month=MM/day=DD/camera_id=cam-XX/`.
3. S3 ObjectCreated → EventBridge rule forwards to ingestion Lambda.
4. Ingestion Lambda parses & validates payload, writes the latest vehicle state to DynamoDB table `VehicleMetadata` (PK: `plate`).
5. DynamoDB Stream emits change record → Alert Dispatcher Lambda.
6. Dispatcher loads active alerts from `VehicleAlerts` (TTL enforced via `expires_at` attribute) and evaluates matching logic (plate / color equality, geo bounding box).
7. Matches publish structured messages to an SNS topic → email/SMS (subscribers).
8. Historical queries (not fully implemented in code here) run via Athena on the partitioned S3 data (described in `docs/REPORT.md`).

## 🧩 AWS Resources (Deployed / Intended)
| Layer | Services Used | Purpose |
|-------|---------------|---------|
| Ingestion | S3, EventBridge | Durable landing zone & event routing |
| Compute | Lambda (Ingestion, Dispatcher) | Stateless transformation & alert evaluation |
| Hot Store | DynamoDB (`VehicleMetadata`, `VehicleAlerts`) | Latest vehicle state + active alert rules |
| Notifications | SNS | Multi-protocol alert fan‑out |
| Analytics (Design) | Athena, Glue Data Catalog | SQL over partitioned raw events in S3 |
| Security | IAM Roles / Policies, KMS (planned) | Least privilege, encryption |
| Observability (Planned) | CloudWatch Logs & Metrics, Alarms | Throughput, latency, alert counts |

> NOTE: Infrastructure as Code is intentionally omitted in this snapshot to keep focus on Lambda logic and scripts. Adding an `infra/` module (CDK/Terraform) is an obvious extension and is outlined under “Next Extensions for Employers”.

## 📂 Repository Structure
| Path | Description |
|------|-------------|
| `lambda_function.py` | S3 → DynamoDB ingestion handler (latest vehicle metadata). |
| `alert_dispatcher.py` | DynamoDB Stream → SNS alert matcher. |
| `seed_alerts.py` | Seeds sample alert rules (plate / color / geo) with TTL. |
| `tests/prepare_events.py` | Deterministic bulk synthetic event generator. |
| `upload_test_events.ps1` | Rate‑controlled PowerShell uploader to S3. |
| `docs/REPORT.md` | Condensed academic report (cost model, trade‑offs). |
| `tests/` | JSON fixtures & helper scripts. |
| `try.html` | Separate UI prototype (not part of backend). |
| `generated_events/` | Ignored directory for generated events and manifest. |

## 🚀 Quick Start (Local / Ad‑hoc Simulation)
Prerequisites: Python 3.11+, AWS CLI configured (profile with S3 + DynamoDB + SNS access). Optional: LocalStack for offline emulation.

Create virtual environment & install:
```bash
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

Generate synthetic events:
```bash
python tests/prepare_events.py --count 1000 --out-dir generated_events --cameras 50
```

Upload at controlled rate (PowerShell example, 10 events/sec for 30s):
```powershell
./upload_test_events.ps1 -RatePerSecond 10 -DurationSeconds 30 -Bucket your-raw-events-bucket
```

Seed sample alerts (dry run first):
```bash
python seed_alerts.py --table VehicleAlerts --dry-run
```
Remove `--dry-run` to persist.

## 🧪 Core Lambda Responsibilities
### Ingestion (`lambda_function.lambda_handler`)
Inputs: EventBridge payload referencing S3 object.
Steps: Fetch JSON → validate required fields → put latest state (plate as key) → structured logging.
Errors: Returns status JSON; malformed events rejected early.

### Alert Dispatcher (`alert_dispatcher.lambda_handler`)
Inputs: DynamoDB Stream record (INSERT/MODIFY of `VehicleMetadata`).
Steps: Scan active (non‑expired) alerts → evaluate criteria → publish SNS for each match.
Future: Replace Scan with Query via GSI or cached ruleset.

## 🗄️ Data & Alert Model
Vehicle item example:
```json
{
  "plate": "123-45-678",
  "timestamp": "2025-05-16T14:23:41Z",
  "color": "blue",
  "location": {"lat": 32.168, "lon": 34.793},
  "camera_id": "cam-41",
  "snapshot_path": "s3://mobility-monitor-snapshots/cam-41/snap-829477.jpg"
}
```
Alert item example:
```json
{
  "alert_id": "alert-color-blue",
  "type": "color",
  "criteria": {"color": "blue"},
  "expires_at": 1766036400,
  "target": "email"
}
```

## 🔐 Security (Conceptual Configuration)
Minimal least‑privilege policies:
- Ingestion Lambda: `s3:GetObject` (specific bucket/prefix), `dynamodb:PutItem` (VehicleMetadata), logs.
- Dispatcher Lambda: `dynamodb:Scan|Query` (VehicleAlerts), `sns:Publish` (alerts topic), logs.
- DynamoDB TTL enabled on `VehicleAlerts.expires_at`.
Planned hardening: KMS CMKs, parameterized environment variables, structured audit logs, WAF for future API layer.

## 📊 Observability (Planned Enhancements)
Embedded metrics: `EventsProcessed`, `ActiveAlertsLoaded`, `AlertsMatched`, `PublishFailures`.
Structured JSON logs already introduced in ingestion Lambda; to extend to dispatcher.
CloudWatch Alarms: DynamoDB throttles, DLQ depth, publish failures, EventBridge failure metrics.

## 💰 Cost & Scaling (See `docs/REPORT.md`)
Summarized annual estimates (50 vs 500 cameras) including Lambda, DynamoDB, S3 tiering, EventBridge, SNS, Athena. Design favors:
- Pay‑per‑use (Lambda, Athena)
- Lifecycle transitions (S3 Standard → Glacier Deep Archive)
- Partition pruning to minimize Athena scanned bytes

## 🧭 Design Trade‑offs
| Decision | Choice | Trade‑off |
|----------|--------|-----------|
| Ingestion | S3 events | Presigned complexity vs low cost & native events |
| Hot Store | DynamoDB | Limited ad‑hoc querying vs simplicity & Streams |
| Analytics | Athena | Higher latency vs no cluster mgmt |
| Alerts | DynamoDB Streams + Lambda | Scan cost at scale vs simplicity to start |
| Compute | Lambda | 15‑min limit vs zero idle cost |

## 🛠️ Next Extensions (Employer‑Facing Roadmap)
1. Infrastructure as Code (`infra/`): CDK stacks for S3, EventBridge rules, DynamoDB tables (with TTL + GSIs), SNS topic, IAM roles, CloudWatch alarms.
2. Testing: `pytest` suite with `moto` / `localstack` for unit + light integration; contract tests for alert matching logic.
3. Performance Optimization: Replace full table scan with pre-loaded alert cache or GSI queries per alert type.
4. CI/CD: GitHub Actions (lint → test → security scan → synth → deploy). Add badges.
5. Observability: Unified JSON logging, EMF metrics, cost anomaly alarms, dashboard JSON export.
6. API Layer: API Gateway + query Lambdas (plate history, camera counts, geo search backed by Athena) to demonstrate multi-tier access.
7. Geospatial Enhancement: Geohash or S2 cell indexing instead of raw bounding box.

## 🧪 Suggested Test Cases (Planned)
- Ingestion: Missing field rejection, idempotent overwrite (same plate different timestamp).
- Alert Matching: Plate, color, geo boundary, non-match, expired alert ignored.
- Error Paths: Malformed JSON object, SNS publish failure (mocked) surfaces metric.

## 🧑‍💻 DevOps Focus Areas Demonstrated
- Event-driven orchestration (S3 → EventBridge → Lambda → DynamoDB → Stream → Lambda → SNS)
- Partition strategy & TTL usage
- Synthetic load generation & controlled ingestion rate testing
- Production-minded logging refactor (structured JSON)

## 📄 License
Licensed under the MIT License. See `LICENSE` for full text. All data in this repository is synthetic and for educational demonstration only.