"""Behavior tests for the bundled workflow files.

scripts/validate_stack.py checks that each workflow is a readable export.
These tests check what matters at run time:

- the SMS send node is only reachable through the "TCPA Pass?" true output
- the SMS check Code node blocks when opt-in is not confirmed, on Sundays,
  outside 8:00 to 19:00 New York time, and when fields are missing
  (run with Node.js, skipped when node is not installed)
- internal health check URLs point at services that exist in
  docker-compose.yml, on the port the service listens on

Nothing here talks to n8n, Docker or any API.
"""

import json
import re
import shutil
import subprocess
from pathlib import Path
from urllib.parse import urlparse

import pytest

REPO = Path(__file__).resolve().parents[1]
WORKFLOWS = REPO / "workflows"
SMS = "sms-send-openphone.json"
SEND_NODE = "Send SMS via OpenPhone"
GATE = "TCPA Pass?"

# Runs an n8n Code node body with a minimal $input and a fixed clock.
NODE_RUNNER = r"""
const vm = require('vm');
let s = '';
process.stdin.on('data', d => s += d).on('end', () => {
  const { code, items, now } = JSON.parse(s);
  class FixedDate extends Date { constructor(...a) { a.length ? super(...a) : super(now); } }
  const $input = { first: () => items[0], all: () => items };
  const out = vm.runInNewContext('(() => {' + code + '\n})()', { $input, Date: FixedDate });
  process.stdout.write(JSON.stringify(out));
});
"""


def load(name):
    return json.loads((WORKFLOWS / name).read_text(encoding="utf-8"))


def node(data, name):
    matches = [n for n in data["nodes"] if n["name"] == name]
    assert len(matches) == 1, f"expected one node named {name!r}"
    return matches[0]


def reachable(data, start, skip_edge=None):
    seen, todo = {start}, [start]
    while todo:
        current = todo.pop()
        for index, targets in enumerate(data["connections"].get(current, {}).get("main", [])):
            if skip_edge == (current, index):
                continue
            for target in targets or []:
                if target["node"] not in seen:
                    seen.add(target["node"])
                    todo.append(target["node"])
    return seen


def run_check(body, now):
    if not shutil.which("node"):
        pytest.skip("node is not installed")
    code = node(load(SMS), "TCPA Compliance Check")["parameters"]["jsCode"]
    payload = json.dumps({"code": code, "items": [{"json": {"body": body}}], "now": now})
    result = subprocess.run(["node", "-e", NODE_RUNNER], input=payload, capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)[0]["json"]


def test_send_only_after_the_gate_passes():
    data = load(SMS)
    assert SEND_NODE in reachable(data, "Webhook")
    assert SEND_NODE not in reachable(data, "Webhook", skip_edge=(GATE, 0))
    condition = node(data, GATE)["parameters"]["conditions"]["conditions"][0]
    assert condition["leftValue"] == "={{ $json.tcpa_pass }}"
    assert condition["rightValue"] is True


GOOD = {"to": "+15555550123", "from": "+15555550100", "message": "Hello", "opted_out": False}
MONDAY_10_NY = "2026-12-07T15:00:00Z"


@pytest.mark.parametrize(
    "body,now,passes",
    [
        (GOOD, MONDAY_10_NY, True),
        ({**GOOD, "opted_out": True}, MONDAY_10_NY, False),
        ({k: v for k, v in GOOD.items() if k != "opted_out"}, MONDAY_10_NY, False),
        (GOOD, "2026-12-06T15:00:00Z", False),  # Sunday 10:00
        (GOOD, "2026-12-07T12:59:00Z", False),  # Monday 07:59
        (GOOD, "2026-12-08T00:00:00Z", False),  # Monday 19:00
        (GOOD, "2026-12-05T15:00:00Z", True),   # Saturday 10:00
        ({**GOOD, "to": ""}, MONDAY_10_NY, False),
        ({**GOOD, "message": ""}, MONDAY_10_NY, False),
        ({**GOOD, "to": "12345"}, MONDAY_10_NY, False),
    ],
)
def test_sms_check(body, now, passes):
    out = run_check(body, now)
    assert out["tcpa_pass"] is passes, out


def test_internal_health_urls_match_compose_services():
    compose = (REPO / "docker-compose.yml").read_text(encoding="utf-8")
    services = set(re.findall(r"^  ([a-z0-9-]+):\s*$", compose.split("\nservices:", 1)[1], re.MULTILINE))
    container_ports = {"postgres": 5432, "n8n": 5678, "openclaw-gateway": 18789}
    assert services == set(container_ports), services
    for item in load("service-health-check.json")["nodes"]:
        url = item["parameters"].get("url", "")
        host = urlparse(url).hostname
        if not host or host in {"localhost", "127.0.0.1"} or "." in host:
            continue
        assert host in services, f"{item['name']} calls {url}; no such compose service"
        assert urlparse(url).port == container_ports[host], f"{item['name']} uses the wrong port: {url}"
