"""Verify incident detection and recovery in an isolated CI lab."""

import json
import os
import time
from pathlib import Path
from urllib.request import urlopen
from urllib.error import HTTPError

API = "http://127.0.0.1:8000"
PROM = "http://127.0.0.1:9090"
AM = "http://127.0.0.1:9093"
ALERT = "DemoApiHigh5xxErrorRate"


def get_json(url):
    with urlopen(url, timeout=5) as response:
        return json.load(response)


def request_status(path, expected):
    try:
        with urlopen(API + path, timeout=5) as response:
            status = response.status
    except HTTPError as error:
        status = error.code
        error.close()

    if status != expected:
        raise RuntimeError(
            f"{path}: expected {expected}, got {status}"
        )


def prometheus_state():
    data = get_json(PROM + "/api/v1/rules?type=alert")

    if data.get("status") != "success":
        raise RuntimeError("Prometheus API query failed")

    rules = [
        rule
        for group in data["data"]["groups"]
        for rule in group["rules"]
        if rule.get("name") == ALERT
    ]

    if len(rules) != 1 or rules[0].get("health") != "ok":
        raise RuntimeError("Expected healthy alert rule")

    return rules[0]["state"]


def alertmanager_active():
    alerts = get_json(AM + "/api/v2/alerts")

    if not isinstance(alerts, list):
        raise RuntimeError("Unexpected Alertmanager response")

    return any(
        alert["labels"].get("alertname") == ALERT
        and alert["labels"].get("service") == "demo-api"
        for alert in alerts
    )


def exercise_until(path, status, check, timeout):
    deadline = time.monotonic() + timeout

    while time.monotonic() < deadline:
        for _ in range(10):
            request_status(path, status)
            time.sleep(0.5)

        if check():
            return

    raise RuntimeError(f"Timed out testing {path}")


def main():
    # Prevent accidental incident injection into a normal lab.
    fixture = Path(".secrets/slack_webhook_url")

    if (
        os.getenv("GITHUB_ACTIONS") != "true"
        or not fixture.is_file()
        or fixture.read_text().strip()
        != "https://example.invalid/slack-webhook"
    ):
        raise SystemExit(
            "Run only in isolated GitHub Actions CI"
        )

    request_status("/health", 200)

    if prometheus_state() != "inactive":
        raise RuntimeError("Incident already present")

    if alertmanager_active():
        raise RuntimeError("Alert already present")

    print("Healthy baseline: VERIFIED", flush=True)

    started = time.monotonic()

    print("Injecting controlled HTTP 500 errors", flush=True)

    exercise_until(
        "/error",
        500,
        lambda: prometheus_state() == "firing",
        180,
    )

    print("Prometheus incident detection: PASSED", flush=True)
    print(
        f"Detection elapsed: {time.monotonic()-started:.1f}s",
        flush=True,
    )

    exercise_until(
        "/error",
        500,
        alertmanager_active,
        90,
    )

    print("Alertmanager incident receipt: PASSED", flush=True)

    recovery_started = time.monotonic()

    print("Restoring healthy HTTP traffic", flush=True)

    exercise_until(
        "/health",
        200,
        lambda: (
            prometheus_state() == "inactive"
            and not alertmanager_active()
        ),
        420,
    )

    print("Prometheus alert resolution: PASSED", flush=True)
    print("Alertmanager alert cleared: PASSED", flush=True)
    print(
        f"Recovery elapsed: "
        f"{time.monotonic()-recovery_started:.1f}s",
        flush=True,
    )

    request_status("/work", 200)

    print("Application recovery: VERIFIED", flush=True)
    print("End-to-end incident lifecycle: PASSED")


if __name__ == "__main__":
    main()
