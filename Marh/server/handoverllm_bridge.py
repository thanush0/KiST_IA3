#!/usr/bin/env python3
"""Local HTTP bridge for the bundled city-aware HandoverLLM checkpoint."""
from __future__ import annotations
import argparse, json, os, sys, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "handoverllm"))

import numpy as np
from ai_ran_llm.inference import HandoverLLM, report_to_observation, stack_observations

def log(message):
    print(f"[{time.strftime('%H:%M:%S')}] [HandoverLLM] {message}", flush=True)

MODEL_CELL_COUNT = 19
BASE_THRESHOLD = 0.5
GUARD_WINDOW_S = 2.0
GUARD_THRESHOLD = 0.9
GUARD_MARGIN_DB = 5.0
RESCUE_SINR_DB = -6.0

class Runtime:
    def __init__(self, checkpoint: str):
        self.llm = HandoverLLM.load(checkpoint, device="cpu")
        self.obs_cfg = self.llm.tok.obs_cfg
        try:
            import torch
            ckpt = torch.load(checkpoint, map_location="cpu", weights_only=False)
            self.llm.checkpoint_validation = ckpt.get("val")
            self.llm.checkpoint_epoch = ckpt.get("epoch")
        except Exception:
            self.llm.checkpoint_validation = None
            self.llm.checkpoint_epoch = None
        self.ue_state = {}
        self.started = time.monotonic()
        self.calls = 0
        self.last_latency_ms = 0.0

    def infer(self, reports):
        start = time.perf_counter()
        supported, unsupported = [], []
        for r in reports:
            try:
                sid = int(r["serving_cell"])
                if sid < 0 or sid >= MODEL_CELL_COUNT:
                    raise ValueError("serving cell is outside trained model cell range 0–18")
                if not r.get("neighbors"):
                    raise ValueError("no mapped neighbour cells were supplied")
                for n in r["neighbors"]:
                    cid = int(n["cell_id"])
                    if cid < 0 or cid >= MODEL_CELL_COUNT:
                        raise ValueError("neighbour cell is outside trained model cell range 0–18")
                supported.append(r)
            except (KeyError, TypeError, ValueError) as e:
                unsupported.append({"ue_id": r.get("ue_id"), "status": "UNSUPPORTED", "reason": str(e)})
        results = []
        # Diagnostics are observational only: never alter the trained model's
        # probabilities or decision threshold based on these summaries.
        diag_p_stay, diag_p_ho_action, diag_best_candidate = [], [], []
        # Chunking bounds CPU memory for large UE populations.
        for offset in range(0, len(supported), 128):
            batch = supported[offset:offset+128]
            obs_list = [report_to_observation(r, self.obs_cfg) for r in batch]
            obs = stack_observations(obs_list)
            p_stay, p_ho = self.llm.score(self.llm.tok.encode_prompts(obs))
            diag_p_stay.extend(np.asarray(p_stay, dtype=float).tolist())
            diag_p_ho_action.extend(np.asarray(p_ho, dtype=float).sum(axis=1).tolist())
            diag_best_candidate.extend(np.asarray(p_ho, dtype=float).max(axis=1).tolist())
            thresholds = np.full(obs.nbr_ids.shape, BASE_THRESHOLD, dtype=float)
            now = time.monotonic()
            for i, r in enumerate(batch):
                uid = str(r["ue_id"])
                serving = int(r["serving_cell"])
                state = self.ue_state.get(uid)
                if state is None:
                    state = {"last_serving": serving, "previous": -1, "handover_at": float("-inf")}
                elif serving != state["last_serving"]:
                    state["previous"] = state["last_serving"]
                    state["handover_at"] = now
                    state["last_serving"] = serving
                recent = (now - state["handover_at"] <= GUARD_WINDOW_S and
                          float(r.get("sinr_db", 0.0)) >= RESCUE_SINR_DB)
                serving_rsrp = float(r["serving_rsrp"][-1])
                for j, neighbour in enumerate(r["neighbors"][:obs.nbr_ids.shape[1]]):
                    if recent and int(neighbour["cell_id"]) == state["previous"]:
                        thresholds[i, j] = GUARD_THRESHOLD
                        if float(neighbour["rsrp"][-1]) - serving_rsrp < GUARD_MARGIN_DB:
                            thresholds[i, j] = np.inf
                self.ue_state[uid] = state
            ok = p_ho >= thresholds
            k = np.where(ok, p_ho, -1.0).argmax(axis=1)
            rows = np.arange(len(k))
            do_ho = ok[rows, k]
            targets = np.where(do_ho, obs.nbr_ids[rows, k], -1)
            for i, r in enumerate(batch):
                target = int(targets[i])
                probs = {}
                for cell, prob in zip(obs.nbr_ids[i], p_ho[i]):
                    probs.setdefault(str(int(cell)), round(float(prob), 4))
                results.append({
                    "ue_id": r["ue_id"],
                    "status": "OK",
                    "action": "HANDOVER" if target >= 0 else "STAY",
                    "target_cell": target if target >= 0 else None,
                    "confidence": round(float(p_ho[i, k[i]]) if target >= 0 else float(p_stay[i]), 4),
                    "p_stay": round(float(p_stay[i]), 4),
                    "p_handover": probs,
                    "source": "trained_handoverllm",
                    "return_guard": True,
                    "guard_parameters": {"window_s": GUARD_WINDOW_S, "threshold": GUARD_THRESHOLD,
                                         "margin_db": GUARD_MARGIN_DB, "rescue_sinr_db": RESCUE_SINR_DB}
                })
        results.extend(unsupported)
        # Keep output order aligned with input.
        by_id = {str(x.get("ue_id")): x for x in results}
        ordered = [by_id.get(str(r.get("ue_id")), {"ue_id":r.get("ue_id"),"status":"ERROR"}) for r in reports]
        self.calls += 1
        self.last_latency_ms = (time.perf_counter() - start) * 1000
        handovers = sum(x.get('action') == 'HANDOVER' for x in ordered)
        stays = sum(x.get('action') == 'STAY' for x in ordered)
        if diag_p_stay:
            stay = np.asarray(diag_p_stay, dtype=float)
            ho_action = np.asarray(diag_p_ho_action, dtype=float)
            best = np.asarray(diag_best_candidate, dtype=float)
            log(f"Probability diagnostics: P(STAY) mean={stay.mean():.3f}, min={stay.min():.3f}, max={stay.max():.3f} | "
                f"P(HO action) mean={ho_action.mean():.3f}, max={ho_action.max():.3f} | "
                f"best neighbour P(HO,target) mean={best.mean():.3f}, max={best.max():.3f} | "
                f"threshold={BASE_THRESHOLD:.2f}")
        log(f"Inference #{self.calls}: {len(reports)} reports | {len(supported)} supported | {len(unsupported)} unsupported | {handovers} HANDOVER | {stays} STAY | {self.last_latency_ms:.1f} ms")
        return ordered

runtime = None
class Handler(BaseHTTPRequestHandler):
    def send_json(self, code, obj):
        body = json.dumps(obj, allow_nan=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            # The browser may abandon an obsolete snapshot while CPU inference runs.
            # This is a disconnected client, not a model inference failure.
            return
    def do_OPTIONS(self):
        self.send_json(204, {})
    def do_GET(self):
        if self.path == "/healthz":
            self.send_json(200, {"status":"ok","model":"city_radio_map_e3.pt",
                "architecture":"HandoverLLM","device":"cpu","return_guard":True,
                "model_cell_count":MODEL_CELL_COUNT,"calls":runtime.calls,
                "last_latency_ms":round(runtime.last_latency_ms,2),
                "obs_config":runtime.llm.tok.obs_cfg.__dict__,
                "validation_metrics":getattr(runtime.llm, "checkpoint_validation", None),
                "checkpoint_epoch":getattr(runtime.llm, "checkpoint_epoch", None),
                "radio_map_context_required":bool(runtime.llm.tok.obs_cfg.use_radio_map),
                "radio_map_context_supplied_by_current_api":False})
        else:
            self.send_json(404, {"error":"not found"})
    def do_POST(self):
        if self.path != "/v1/infer":
            self.send_json(404, {"error":"not found"}); return
        try:
            length = int(self.headers.get("Content-Length","0"))
            payload = json.loads(self.rfile.read(length))
            reports = payload if isinstance(payload,list) else payload.get("reports",[])
            if not isinstance(reports,list):
                raise ValueError("expected a reports array")
            self.send_json(200, {"results":runtime.infer(reports),
                                 "latency_ms":round(runtime.last_latency_ms,2),
                                 "model":"HandoverLLM city_radio_map_e3"})
        except (BrokenPipeError, ConnectionResetError):
            return
        except Exception as e:
            self.send_json(400, {"error":str(e)})
    def log_message(self, fmt, *args):
        pass

def main():
    global runtime
    ap=argparse.ArgumentParser()
    ap.add_argument("--checkpoint",default=str(ROOT/"handoverllm/checkpoints/city_radio_map_e3.pt"))
    ap.add_argument("--host",default="127.0.0.1")
    ap.add_argument("--port",type=int,default=8081)
    a=ap.parse_args()
    log(f"Loading checkpoint: {a.checkpoint}")
    runtime=Runtime(a.checkpoint)
    server=ThreadingHTTPServer((a.host,a.port),Handler)
    log(f"Ready at http://{a.host}:{a.port} | CPU | {MODEL_CELL_COUNT} trained cells | ReturnGuard enabled")
    try: server.serve_forever()
    except KeyboardInterrupt: pass
    finally: server.server_close()

if __name__=="__main__": main()
