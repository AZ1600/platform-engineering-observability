"""Verify that a Loki log matches an actual span in Tempo."""

import base64
import json
import re
import secrets
import time
from urllib.request import Request, urlopen
from urllib.parse import urlencode
from urllib.error import URLError


def get_json(url, headers=None):
    request = Request(
        url,
        headers=headers or {"Accept": "application/json"},
    )
    with urlopen(request, timeout=5) as response:
        return json.load(response)


def wait_for(description, check, timeout=120):
    deadline = time.monotonic() + timeout
    last_error = None

    while time.monotonic() < deadline:
        try:
            result = check()
            if result:
                return result
        except (URLError, ValueError, TimeoutError) as error:
            last_error = error

        time.sleep(2)

    raise SystemExit(
        f"{description}: FAILED. Last error: {last_error}"
    )


def normalize_id(value, length):
    if not isinstance(value, str):
        return ""

    if re.fullmatch(
        rf"[0-9a-fA-F]{{{length * 2}}}", value
    ):
        return value.lower()

    try:
        decoded = base64.b64decode(value, validate=True)
        return decoded.hex() if len(decoded) == length else ""
    except ValueError:
        return ""


def walk_objects(value):
    if isinstance(value, dict):
        yield value
        for child in value.values():
            yield from walk_objects(child)
    elif isinstance(value, list):
        for child in value:
            yield from walk_objects(child)


def main():
    trace_id = secrets.token_hex(16)
    parent_id = secrets.token_hex(8)
    start = time.time_ns() - 5_000_000_000

    response = get_json(
        "http://127.0.0.1:8000/work",
        {
            "traceparent": f"00-{trace_id}-{parent_id}-01",
            "Accept": "application/json",
        },
    )

    if response.get("status") != "completed":
        raise SystemExit("Application request failed")

    print("Application request completed")
    print(f"Expected trace ID: {trace_id}")

    def find_log():
        params = urlencode({
            "query": (
                '{service_name="demo-api"}'
                f' |= "{trace_id}"'
                ' |= "work completed"'
            ),
            "start": str(start),
            "end": str(time.time_ns()),
            "limit": 20,
        })

        data = get_json(
            "http://127.0.0.1:3100/loki/api/v1/"
            f"query_range?{params}"
        )

        for stream in data.get("data", {}).get("result", []):
            for entry in stream.get("values", []):
                log = json.loads(entry[1])

                if (
                    log.get("trace_id") == trace_id
                    and log.get("route") == "/work"
                    and log.get("status_code") == 200
                    and re.fullmatch(
                        r"[0-9a-f]{16}",
                        log.get("span_id") or "",
                    )
                ):
                    return log

        return None

    log = wait_for("Loki log correlation", find_log)
    span_id = log["span_id"]

    print("Loki structured log: VERIFIED")
    print(f"Loki trace ID: {trace_id}")
    print(f"Loki span ID: {span_id}")

    def find_trace():
        data = get_json(
            f"http://127.0.0.1:3200/api/traces/{trace_id}"
        )

        for span in walk_objects(data):
            found_trace = normalize_id(
                span.get("traceId", span.get("traceID")), 16
            )
            found_span = normalize_id(
                span.get("spanId", span.get("spanID")), 8
            )

            if (
                found_trace == trace_id
                and found_span == span_id
                and span.get("name") == "perform-demo-work"
            ):
                return span

        return None

    span = wait_for("Tempo trace correlation", find_trace)

    print("Tempo distributed trace: VERIFIED")
    print(f"Matched span: {span['name']}")
    print("Trace ID correlation: PASSED")
    print("Span ID correlation: PASSED")
    print("End-to-end log-to-trace correlation PASSED")


if __name__ == "__main__":
    main()
