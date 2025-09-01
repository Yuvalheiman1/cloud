# Serverless Event-Driven Mobility Monitor

Date: August 24, 2025

## Team Members
- Shira Porat (322359134)
- Yuval Heiman (20723775)
- Tomer Aharoni (319096921)

## Executive Summary
A serverless, event-driven architecture for a municipal Mobility Monitor system (50–500 ANPR cameras). Provides real-time vehicle tracking, querying, and alerting with high availability, security, and cost efficiency using AWS managed services.

### Key Design Decisions
- AWS-native serverless components (Lambda, S3, DynamoDB, EventBridge, SNS, Athena)
- EventBridge for decoupled, filtered fan-out
- Multi-tier storage: DynamoDB (hot) + S3 (cold, analytical) + Athena (SQL over data lake)
- Real-time alerting via DynamoDB Streams
- TTL-based alert lifecycle & partitioned S3 layout for cost control

### Estimated Annual Costs
| Scale | Annual | 5-Year |
|-------|--------|-------|
| 50 cameras | $5,520 | $27,600 |
| 500 cameras | $42,360 | $211,800 |

(Details in Cost Analysis section.)

## End-to-End Architecture & Data Flow
1. Cameras upload JSON events + snapshots to S3 (partitioned paths).
2. S3 ObjectCreated -> EventBridge bus rule.
3. Processing Lambda validates/enriches -> DynamoDB `VehicleMetadata` & raw persistence.
4. DynamoDB Stream entry triggers Alert Dispatcher.
5. Dispatcher evaluates active alerts in `VehicleAlerts` (TTL) and publishes SNS notifications.
6. Historical / analytical queries executed via Athena on S3 partitions.
7. API Gateway fronts query Lambdas (real-time vs analytical routing).

## Service Selection & Trade-offs
| Component | Chosen | Alternative | Rationale |
|-----------|--------|------------|-----------|
| Ingestion | S3 | API Gateway | Direct large uploads, low cost, native events |
| Compute | Lambda | ECS Fargate | Zero-admin, per-request scaling |
| Event Bus | EventBridge | SQS/SNS only | Filtering + multi-target fan-out |
| Hot Store | DynamoDB | Aurora Serverless | Predictable performance, streams |
| Analytics | Athena | OpenSearch | Pay-per-query, no cluster mgmt |
| Object Store | S3 | EFS | Lifecycle + tiering |
| Notifications | SNS | SES only | Multiprotocol fan-out |

Key trade-offs: S3 presigned complexity vs cost; DynamoDB limited ad-hoc vs simplicity; Athena latency vs no cluster overhead; Lambda timeout vs zero idle cost.

## Detailed Cost Analysis (Summary)
(Full tabulation retained in original report.) Core drivers: Lambda invocations, DynamoDB R/W capacity, S3 storage with lifecycle, EventBridge events, Athena scanned TB, SNS notifications.

## Query Patterns
- Plate daily trajectory (DynamoDB GSI: plate + timestamp range)
- Camera traffic in time window (GSI: camera_id + timestamp)
- Color/geofence search (Athena geospatial calc over pruned partitions)
- Recent vs historical split (DynamoDB <24h, Athena beyond)

## Alerting Patterns
- Plate watch (24h TTL)
- Geofence breach (distance calc vs center, inside/outside)
- Attribute + region match (color + region mapping)

## Scalability Strategy
- Partitioned S3 (year/month/day/camera_id)
- DynamoDB adaptive capacity & GSIs
- Potential Redis cache for frequent lookups at higher scale
- Cross-region replication & PITR
- CTAS-based materialized aggregates (Athena)

## Reliability & Security
- Retries + DLQs on EventBridge/Lambda
- PITR & replication for data durability
- KMS encryption, TLS in transit
- Least privilege IAM roles
- Private endpoints / WAF (future)

## Observability
- CloudWatch metrics: EventsProcessed, AlertsMatched, PublishFailures
- Structured JSON logs with correlation IDs
- Alarms on throttles, DLQ depth, Athena scan anomalies

## Future Enhancements
- Infrastructure as Code (CDK/Terraform) in `infra/`
- Automated CI/CD (lint, test, synth, deploy)
- Pydantic validation & schema registry integration
- Geohash indexing for proximity queries
- Streaming enrichment (Kinesis Firehose optional)

---
This condensed report mirrors the academic submission while fitting repository documentation conventions. For full narrative paragraphs, retain the source document offline or attach as appendix.
