# Platform Engineering Observability

[![Validate Observability Configuration](https://github.com/AZ1600/platform-engineering-observability/actions/workflows/validate-observability.yml/badge.svg)](https://github.com/AZ1600/platform-engineering-observability/actions/workflows/validate-observability.yml)

**An observability and Site Reliability Engineering (SRE) lab that validates the full operational lifecycle: telemetry collection, incident detection, investigation and recovery.**

Built with FastAPI, OpenTelemetry, Prometheus, Grafana, Loki, Tempo, Alertmanager and Docker Compose. The stack runs locally and in GitHub Actions without cloud infrastructure.

## Verified engineering results

| Capability | Evidence |
| --- | --- |
| Prometheus rule testing | [21 synthetic scenarios](prometheus/tests/rules.test.yml) cover outages, idle periods, missing scrapes and recovery |
| Alertmanager routing | [Docker integration test](scripts/test-alert-routing.py) verifies receiver selection and suppression of matching warnings for both SLOs |
| End-to-end telemetry | Application metrics, structured logs and distributed traces verified |
| Log-to-trace correlation | Matching trace ID, span ID and `perform-demo-work` operation verified |
| Incident detection | 90.5 seconds in the CI hardening PR run |
| Alert recovery | 266.2 seconds in the same controlled incident experiment |
| Incident response | Prometheus firing, Alertmanager receipt, alert clearance and application recovery verified |
| CI hardening | Commit-pinned checkout, disabled credential persistence, Ubuntu 24.04 runner and digest-pinned application base image |

The detection and recovery timings come from the [successful CI run for PR #26](https://github.com/AZ1600/platform-engineering-observability/actions/runs/46911445457), 2 December 2026. The earlier [incident lifecycle run](https://github.com/AZ1600/platform-engineering-observability/actions/runs/46904289386) measured 85.4 seconds for detection and 266.2 seconds for alert recovery.

These timings describe individual lab runs. Estimating production MTTD, MTTR or long-term SLO compliance requires a longer observation period.

## Architecture

```mermaid
flowchart LR
    Client["Client / test traffic"] --> API["FastAPI demo-api"]
    API -->|Metrics scrape| Prom["Prometheus"]
    Node["Node Exporter"] -->|Host metrics| Prom
    API -->|Structured log file| OTel["OpenTelemetry Collector"]
    API -->|OTLP traces| OTel
    OTel --> Loki["Loki"]
    OTel --> Tempo["Tempo"]
    Prom --> Grafana["Grafana dashboards"]
    Loki --> Grafana
    Tempo --> Grafana
    Loki -. Trace ID correlation .-> Tempo
    Prom -->|Alert rules| AM["Alertmanager"]
    AM -->|Notifications| Slack["Slack"]
```

| Layer | Implementation |
| --- | --- |
| Application | FastAPI, Uvicorn, instrumented endpoints and controlled failure scenarios |
| Metrics | Prometheus, Node Exporter, RED monitoring and latency histograms |
| Logs | Structured JSON logs collected by OpenTelemetry and stored in Loki |
| Traces | OpenTelemetry SDK and Collector, Tempo, nested spans |
| Visualisation | Provisioned Grafana dashboards and data sources |
| Reliability | SLIs, SLOs, error-budget indicators and multi-window burn-rate alerts |
| Incident routing | Prometheus to Alertmanager and Slack |
| Automation | GitHub Actions, promtool and end-to-end integration tests |

## Observability in practice

### Metrics: RED monitoring

Request rate, errors and duration (RED), including route-level traffic, HTTP 5xx errors and P50/P95/P99 latency.

![Grafana RED application dashboard](docs/screenshots/grafana-demo-api-red-dashboard.png)

### Logs and traces: investigate a request

Application logs carry `trace_id` and `span_id`. Grafana's Loki data source provides a link to Tempo so engineers can investigate the corresponding distributed trace. The CI correlation test independently verifies that a freshly generated request produces a matching log and span.

![Grafana log-to-trace correlation](docs/screenshots/grafana-loki-trace-correlation.png)

[View a nested work trace](docs/screenshots/grafana-tempo-work-trace.png) · [View structured logs](docs/screenshots/grafana-loki-structured-logs.png) · [View an error trace](docs/screenshots/grafana-tempo-error-trace.png)

### Reliability: SLOs and error budgets

| Objective | Target | Allowed bad-event ratio |
| --- | --- | --- |
| Availability | 99% non-5xx requests | 1% |
| Latency | 95% of requests within one second | 5% |

- Five-minute SLI and remaining-budget snapshots, with values clamped between zero and one.
- No-traffic handling avoids treating missing requests as failure.
- Fast-burn alerts: both 1m and 5m burn rates exceed 4x for one minute.
- Slow-burn alerts: both 5m and 15m burn rates exceed 1x for two minutes.

![Grafana SLO and error-budget dashboard](docs/screenshots/grafana-slo-error-budget.png)

The short observation windows are for lab validation, not a rolling monthly error budget.

### How alerts behave during an incident

| Scenario | Expected behaviour |
| --- | --- |
| Every request returns HTTP 5xx and no success series exists | Availability falls to 0%. The service consumes its 1% error allowance at 100× the sustainable rate. |
| Request counters stop increasing | Idle windows produce no availability or latency burn-rate sample. |
| Latency recovers after a sustained spike | The fast-burn alert can clear while the slower windows still justify a warning. |
| Prometheus fails to scrape a target | `TargetDown` fires after one minute of `up == 0`. |
| All demo API scrape samples disappear | `DemoApiScrapeJobMissing` checks a two-minute window and fires if the condition persists for another minute. |

[Alertmanager](alertmanager/alertmanager.yml) groups notifications by alert name, job, service and severity. During a critical availability burn, it suppresses the matching slow-burn warning for the same service, SLO and signal. A latency warning or missing-scrape alert can still reach the configured receiver. [PR #48](https://github.com/AZ1600/platform-engineering-observability/pull/48) adds the routing policy and its integration test.

## Incident detection and recovery case study

The automated test deliberately generates HTTP 500 responses against the isolated CI stack. It preserves the real alert condition: a five-minute error-rate window above 10%, sustained for one minute.

```mermaid
flowchart LR
    A["Healthy baseline"] --> B["Inject HTTP 500 errors"]
    B --> C["Prometheus alert firing"]
    C --> D["Alertmanager receives alert"]
    D --> E["Restore healthy traffic"]
    E --> F["Alert resolves and clears"]
    F --> G["Application recovery verified"]
```

The correlation and incident tests are integrated into CI, with no AWS account or real Slack webhook required. Historical manual Slack notification evidence demonstrates firing and resolved notifications; the automated incident test checks Alertmanager receipt and clearance rather than actual Slack delivery.

[Incident response runbooks](docs/runbooks/incident-response.md) · [Incident test script](scripts/verify-incident.py) · [Correlation test script](scripts/verify-log-trace.py) · [Slack notification evidence](docs/screenshots/slack-application-alert-firing-resolved.png)

## Automated validation and reproducibility

GitHub Actions runs on pull requests to `main` and pushes to `main`.

| Configuration validation | End-to-end smoke test |
| --- | --- |
| Docker Compose validation | Start full stack and wait for readiness |
| Application image build and Python syntax | Generate and verify metrics, logs and traces |
| Prometheus configuration and rule tests | Match a Loki log to its Tempo span |
| Alertmanager configuration, routing and inhibition | Verify incident detection and recovery |
| Grafana dashboard JSON | Collect failure diagnostics and clean up stack |

Security and reproducibility controls include:

- Digest-pinned platform images and Python base image; pinned direct and transitive Python dependencies.
- Non-root demo API (UID/GID 10001), read-only root filesystem, dropped capabilities, `no-new-privileges`, restricted writable `/tmp` and health checks.
- Read-only workflow permissions, commit-pinned checkout and disabled credential persistence.
- Local Slack secret file excluded from Git; harmless dummy webhook fixture in CI.
- Weekly Dependabot configuration for GitHub Actions, Docker, Docker Compose and pip, with updates subject to review and CI. GitHub Actions update jobs have completed successfully; the other ecosystems' initial jobs were observed running at the time of this documentation update.

## Run locally

Prerequisites: Git, Docker Desktop or Docker Engine with Compose, and Python 3 for the host-side verification scripts. Use a dedicated lab environment; the stack binds several local ports.

```bash
git clone https://github.com/AZ1600/platform-engineering-observability.git
cd platform-engineering-observability

mkdir -p .secrets
# Create a dummy webhook only if no existing local secret is present.
if [ ! -f .secrets/slack_webhook_url ]; then
  printf '%s' 'https://example.invalid/slack-webhook' > .secrets/slack_webhook_url
fi

docker compose up -d --build
docker compose ps
```

For real Slack delivery, configure a valid local webhook securely instead of the dummy value. Never commit the webhook. The dummy endpoint cannot deliver notifications.

| Interface | Local URL |
| --- | --- |
| Demo API | http://127.0.0.1:8000 |
| Grafana | http://127.0.0.1:3000 |
| Prometheus | http://127.0.0.1:9090 |
| Alertmanager | http://127.0.0.1:9093 |
| Loki | http://127.0.0.1:3100 |
| Tempo | http://127.0.0.1:3200 |

Generate healthy traffic and validate the running stack:

```bash
curl --fail http://127.0.0.1:8000/work
bash scripts/observability-smoke.sh
```

The incident lifecycle test is intentionally restricted to the isolated GitHub Actions environment. Do not bypass its safety guard to inject incidents into a shared environment.

### Check alert behaviour locally

From the repository root, run the rule tests, validate the Alertmanager configuration and test routing. The routing script starts a temporary container with Slack delivery disabled, checks the Alertmanager API and removes the container.

```bash
docker compose run --rm --no-deps --entrypoint /bin/promtool \
  prometheus test rules /etc/prometheus/tests/rules.test.yml

docker compose run --rm --no-deps --entrypoint /bin/amtool \
  alertmanager check-config /etc/alertmanager/alertmanager.yml

python3 scripts/test-alert-routing.py
```

Stop the lab without deleting named volumes:

```bash
docker compose down
```

## Repository guide

| Path | Purpose |
| --- | --- |
| [app/](app/) | Instrumented demo API, Dockerfile and Python dependency lock |
| [docker-compose.yml](docker-compose.yml) | Reproducible local stack |
| [prometheus/](prometheus/) | Scrape configuration, recording rules, alerts and tests |
| [otel/](otel/) | Telemetry collection and routing |
| [grafana/](grafana/) | Provisioned dashboards and data sources |
| [alertmanager/](alertmanager/) | Alert routing and notification configuration |
| [scripts/](scripts/) | Automated telemetry and incident verification |
| [docs/runbooks/](docs/runbooks/) | Operational incident response documentation |
| [docs/screenshots/](docs/screenshots/) | Historical dashboard, alerting and trace evidence |
| [.github/](.github/) | CI workflow and Dependabot configuration |

[Read the original detailed implementation guide](docs/observability-guide.md) for historical setup, operational examples and additional screenshots.

## Scope and limitations

This is a reproducible local reference implementation, not a production monitoring service. It uses a single demo application, short SLO windows, local telemetry storage and a non-HA stack. Production deployments would require appropriate authentication, access controls, retention, capacity planning, persistent storage and longer SLO windows. The local monitoring interfaces are not intended for public exposure.

## Engineering skills demonstrated

Observability engineering · SRE · platform engineering · OpenTelemetry instrumentation · PromQL · SLO and error-budget design · alert lifecycle validation · incident response · configuration-as-code · container hardening · CI integration testing

## Author

**Olawale Azeez** — Cloud Engineer | Platform Engineer | DevOps Engineer

[Portfolio](https://az1600.github.io) · [GitHub](https://github.com/AZ1600)
