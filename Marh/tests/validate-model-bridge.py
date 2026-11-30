#!/usr/bin/env python3
"""Local smoke test for the bundled HandoverLLM HTTP bridge/checkpoint."""
from __future__ import annotations
import json
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])

def get_json(url: str):
    with urllib.request.urlopen(url, timeout=3) as response:
        return json.loads(response.read())

def post_json(url: str, payload):
    request = urllib.request.Request(url, data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=60) as response:
        return json.loads(response.read())

def main() -> int:
    port = free_port()
    proc = subprocess.Popen([sys.executable, str(ROOT / "server/handoverllm_bridge.py"),
        "--host", "127.0.0.1", "--port", str(port)], cwd=ROOT,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    try:
        health = None
        for _ in range(90):
            if proc.poll() is not None:
                raise RuntimeError("bridge exited before becoming ready")
            try:
                health = get_json(f"http://127.0.0.1:{port}/healthz")
                break
            except Exception:
                time.sleep(0.5)
        assert health and health["status"] == "ok", "health endpoint failed"
        assert health["model"] == "city_radio_map_e3.pt", "unexpected checkpoint"
        assert health["return_guard"] is True, "ReturnGuard is not enabled"
        assert health["model_cell_count"] == 19, "unexpected model cell count"
        assert health["radio_map_context_required"] is True
        assert health["radio_map_context_supplied_by_current_api"] is False

        supported = {"ue_id":"BRIDGE-TEST-UE", "serving_cell":0,
            "speed_kmh":35, "sinr_db":12,
            "serving_rsrp":[-85,-84,-83,-82,-81],
            "neighbors":[{"cell_id":1,"rsrp":[-80,-79,-78,-77,-76]},
                          {"cell_id":2,"rsrp":[-95,-94,-93,-92,-91]}]}
        unsupported = {"ue_id":"BRIDGE-UNSUPPORTED-UE", "serving_cell":19,
            "speed_kmh":20, "sinr_db":8, "serving_rsrp":[-90]*5,
            "neighbors":[{"cell_id":1,"rsrp":[-85]*5}]}
        result = post_json(f"http://127.0.0.1:{port}/v1/infer",
                           {"reports":[supported, unsupported]})
        rows = {row["ue_id"]: row for row in result["results"]}
        assert rows["BRIDGE-TEST-UE"]["status"] == "OK"
        assert rows["BRIDGE-TEST-UE"]["action"] in {"STAY", "HANDOVER"}
        assert rows["BRIDGE-TEST-UE"]["source"] == "trained_handoverllm"
        assert rows["BRIDGE-TEST-UE"]["return_guard"] is True
        assert rows["BRIDGE-UNSUPPORTED-UE"]["status"] == "UNSUPPORTED"
        assert result["latency_ms"] >= 0
        print("PASS bridge health and bundled checkpoint load")
        print("PASS trained model inference response and output schema")
        print("PASS ReturnGuard is enabled and reported")
        print("PASS unsupported 20th model cell is rejected safely")
        print(f"PASS inference latency reported: {result['latency_ms']:.2f} ms")
        return 0
    finally:
        proc.terminate()
        try:
            output, _ = proc.communicate(timeout=8)
        except subprocess.TimeoutExpired:
            proc.kill(); output, _ = proc.communicate()
        if output:
            print("--- bridge output ---")
            print(output.rstrip())

if __name__ == "__main__":
    raise SystemExit(main())
