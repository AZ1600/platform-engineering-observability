"""Test the repository's Alertmanager policy without sending notifications."""
import json
import re
import subprocess
import tempfile
import time
from pathlib import Path
from urllib.error import URLError
from urllib.request import ProxyHandler, Request, build_opener

ROOT = Path(__file__).resolve().parents[1]
HTTP = build_opener(ProxyHandler({}))


def docker(*args):
    return subprocess.check_output(["docker", *args], text=True).strip()


def burn(slo, fast=False, service="demo-api"):
    return dict(alertname=f"DemoApi{slo.title()}{'Fast' if fast else 'Slow'}Burn",
                service=service, slo=slo, signal=slo,
                severity="critical" if fast else "warning")


def verify(url):
    def api(path, payload=None):
        data = None if payload is None else json.dumps(payload).encode()
        req = Request(url + path, data=data, headers={"Content-Type": "application/json"})
        with HTTP.open(req, timeout=3) as response:
            return response.read()

    for _ in range(60):
        try:
            api("/-/ready")
            break
        except (URLError, ConnectionError, TimeoutError):
            time.sleep(0.25)
    else:
        raise RuntimeError("Alertmanager did not become ready")

    warning = burn("availability")
    critical = burn("availability", True)
    latency = burn("latency")
    other = burn("availability", service="other-api")
    missing = dict(alertname="DemoApiScrapeJobMissing", severity="warning",
                   service="demo-api", job="demo-api")
    info = dict(alertname="TestInfo", severity="info")
    alerts = [warning, critical, latency, other, missing, info]
    api("/api/v2/alerts", [{"labels": labels} for labels in alerts])

    def check(inhibited):
        for _ in range(40):
            rows = json.loads(api("/api/v2/alerts"))
            by_labels = {frozenset(r["labels"].items()): r for r in rows}
            errors = []
            for labels in alerts:
                row = by_labels.get(frozenset(labels.items()))
                receiver = "local" if labels == info else "slack-notifications"
                if not row or {r["name"] for r in row["receivers"]} != {receiver}:
                    errors.append((labels, "expected receiver", receiver))
                elif bool(row["status"]["inhibitedBy"]) != (labels in inhibited):
                    errors.append((labels, row["status"]))
            if not errors:
                return
            time.sleep(0.25)
        raise RuntimeError(f"Unexpected alert policy results: {errors}")

    check([warning])
    print("PASS: routes, matching warning, unrelated SLO, service and scrape alert")
    alerts.append(burn("latency", True))
    api("/api/v2/alerts", [{"labels": alerts[-1]}])
    check([warning, latency])
    print("PASS: simultaneous availability and latency inhibition")


def main():
    compose = (ROOT / "docker-compose.yml").read_text()
    image = re.search(r"prom/alertmanager@sha256:[a-f0-9]{64}", compose).group()
    config = (ROOT / "alertmanager/alertmanager.yml").read_text()
    # Retain the receiver names and routing, strip the Slack integration.
    policy, marker, _ = config.partition("    slack_configs:")
    if not marker or "_configs:" in policy:
        raise ValueError("Review the test fixture before testing new receivers")
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "test.yml"
        path.write_text(policy)
        path.chmod(0o644)
        cid = docker("run", "-d", "-p", "127.0.0.1::9093",
                     "-v", f"{path}:/etc/alertmanager/test.yml:ro",
                     image, "--config.file=/etc/alertmanager/test.yml",
                     "--cluster.listen-address=", "--storage.path=/alertmanager")
        try:
            verify("http://" + docker("port", cid, "9093/tcp"))
        except Exception:
            print(docker("logs", cid))
            raise
        finally:
            docker("rm", "-fv", cid)


if __name__ == "__main__":
    main()
