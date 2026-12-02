# Operational Incident Response Runbooks

## Purpose

This document provides operational procedures for
investigating incidents in the local observability platform.

## Incident Response Lifecycle

1. Detect and acknowledge the incident.
2. Assess impact and severity.
3. Investigate metrics, logs and traces.
4. Identify and mitigate the underlying cause.
5. Verify application and alert recovery.
6. Record findings and preventive actions.

## Monitoring Endpoints

| Service | URL |
| --- | --- |
| Grafana | http://localhost:3000 |
| Prometheus | http://localhost:9090 |
| Alertmanager | http://localhost:9093 |
| Loki | http://localhost:3100 |
| Tempo | http://localhost:3200 |
| Demo API | http://localhost:8000 |

---

## Runbook 1: High HTTP Error Rate

Alert: DemoApiHigh5xxErrorRate

Severity: Critical

Trigger: HTTP 5xx error rate above 10% over a
five-minute window, sustained for one minute.

### Investigation

- Inspect the Grafana RED dashboard.
- Identify affected routes and HTTP status codes.
- Query Prometheus:

    sum by (handler, status) (
      rate(http_requests_total{
        job="demo-api",status=~"5.."
      }[5m])
    )

- Query Loki:

    {service_name="demo-api"} | json | level="ERROR"

- Extract the trace ID and inspect the matching
  distributed trace in Tempo.
- Review application container logs:

    docker compose logs --tail=100 demo-api

### Mitigation

- Stop intentional error-generating traffic.
- Investigate recent application or configuration changes.
- Correct the identified fault or roll back the change.
- Avoid restarting services before collecting evidence.

### Recovery Criteria

- HTTP error rate returns to an acceptable level.
- Healthy application requests succeed.
- Prometheus alert becomes inactive.
- Alertmanager clears the incident.

---

## Runbook 2: High Application Latency

Alert: DemoApiHighP95Latency

Severity: Warning

Trigger: P95 latency above one second, using a
five-minute window, sustained for one minute.

### Investigation

- Inspect request duration and route-level metrics.
- Query Prometheus:

    histogram_quantile(
      0.95,
      sum by (le) (
        rate(http_request_duration_highr_seconds_bucket{
          job="demo-api"
        }[5m])
      )
    )

- Inspect slow-operation traces in Tempo.
- Compare parent and child span durations.
- Inspect CPU and memory usage:

    docker stats --no-stream

### Mitigation

- Stop deliberate slow-request generation.
- Identify expensive operations or resource pressure.
- Correct the underlying performance issue.

### Recovery Criteria

- P95 latency returns to one second or below.
- Successful application requests remain available.
- The latency alert resolves.

---

## Runbook 3: Monitoring Target Down

Alert: TargetDown

Severity: Warning

Trigger: Prometheus target unavailable for one minute.

### Investigation

- Inspect Prometheus target health.
- Query:

    up == 0

- Inspect service status:

    docker compose ps

- Identify the failing service and inspect its logs.
- Check container networking and scrape configuration.

### Mitigation

- Correct service configuration or connectivity.
- If necessary, restart only the affected lab service.
- Confirm the service endpoint is reachable.

### Recovery Criteria

- Prometheus reports up=1 for the affected target.
- The target remains healthy.
- TargetDown resolves.

---

## Runbook 4: SLO Error-Budget Burn

Alerts:

- DemoApiAvailabilityFastBurn
- DemoApiAvailabilitySlowBurn
- DemoApiLatencyFastBurn
- DemoApiLatencySlowBurn

### SLO Targets

- Availability: 99%.
- Latency: 95% of requests completed within one second.

Fast-burn alerts use one-minute and five-minute
signals above 4x the sustainable burn rate.

Slow-burn alerts use five-minute and fifteen-minute
signals above 1x the sustainable burn rate.

### Investigation

Inspect the Grafana SLO dashboard and query:

    demo_api:sli_availability_ratio:5m

    demo_api:sli_latency_under_1s_ratio:5m

    demo_api:error_budget_availability_remaining:5m

    demo_api:error_budget_latency_remaining:5m

    demo_api:availability_burn_rate:5m

    demo_api:latency_burn_rate:5m

Investigate failing or slow routes using the
RED dashboard, Loki logs and Tempo traces.

### Mitigation

- Prioritise restoration of service reliability.
- Stop intentional failure or latency generation.
- Investigate and correct the underlying cause.
- Review changes before introducing further risk.

### Recovery Criteria

- Availability and latency indicators recover.
- Burn-rate alerts resolve.
- Healthy traffic remains stable.

The error-budget indicators in this lab use short
observation windows, not a monthly production budget.

---

## Automated Incident Validation Evidence

Date: 2 December 2026

Incident: Controlled HTTP 500 errors in GitHub Actions.

| Measurement | Verified result |
| --- | --- |
| Healthy baseline | Passed |
| Prometheus detection | 85.4 seconds |
| Alertmanager incident receipt | Passed |
| Alert recovery | 266.2 seconds |
| Prometheus alert resolution | Passed |
| Alertmanager alert cleared | Passed |
| Application recovery | Passed |

Evidence:

https://github.com/AZ1600/platform-engineering-observability/actions/runs/46904289386

Automated incident test:

    scripts/verify-incident.py

Automated telemetry correlation test:

    scripts/verify-log-trace.py

These timings represent one controlled CI experiment,
not production MTTD or MTTR statistics.

The CI test verifies Alertmanager receipt and clearance.
Actual Slack notification delivery is not tested in CI.

---

## Post-Incident Review Template

- Incident summary:
- Affected service:
- Severity:
- Detection timestamp:
- Mitigation timestamp:
- Recovery timestamp:
- User impact:
- Root cause:
- Supporting metrics:
- Correlated logs and traces:
- Corrective actions:
- Preventive actions:
- Follow-up owner:
