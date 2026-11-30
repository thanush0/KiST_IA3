"""Client for the Node ZK worker (zk/worker.mjs).

The worker is a long-lived child process; requests are serialized with a lock
and exchanged as JSON lines. It is restarted transparently if it dies.
"""

import json
import logging
import subprocess
import threading
from typing import Any

from .config import get_settings

log = logging.getLogger("proofpass.zk")

TREE_DEPTH = 16
TREE_CAPACITY = 2**TREE_DEPTH


class ZKError(RuntimeError):
    pass


class ZKWorker:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._proc: subprocess.Popen[str] | None = None
        self._next_id = 0

    def _spawn(self) -> subprocess.Popen[str]:
        settings = get_settings()
        if not settings.verification_key_path.exists():
            raise ZKError(
                f"{settings.verification_key_path} not found - run 'npm run build:circuit'"
            )
        try:
            return subprocess.Popen(  # noqa: S603 - fixed argv from server config
                [
                    settings.node_bin,
                    str(settings.zk_worker_path),
                    str(settings.verification_key_path),
                ],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=None,
                text=True,
                bufsize=1,
            )
        except OSError as exc:
            raise ZKError(f"cannot start ZK worker: {exc}") from exc

    def _call_once(self, op: str, params: dict[str, Any]) -> Any:
        if self._proc is None or self._proc.poll() is not None:
            self._proc = self._spawn()
        proc = self._proc
        assert proc.stdin is not None and proc.stdout is not None
        self._next_id += 1
        request_id = self._next_id
        proc.stdin.write(json.dumps({"id": request_id, "op": op, "params": params}) + "\n")
        proc.stdin.flush()
        line = proc.stdout.readline()
        if not line:
            raise BrokenPipeError("ZK worker exited")
        reply = json.loads(line)
        if reply.get("id") != request_id:
            raise ZKError("ZK worker protocol desynchronised")
        if not reply.get("ok"):
            raise ZKError(reply.get("error", "ZK worker error"))
        return reply["result"]

    def call(self, op: str, **params: Any) -> Any:
        with self._lock:
            try:
                return self._call_once(op, params)
            except (BrokenPipeError, OSError):
                log.warning("ZK worker died; restarting")
                self._kill()
                try:
                    return self._call_once(op, params)
                except (BrokenPipeError, OSError) as exc:
                    self._kill()
                    raise ZKError("ZK worker is unavailable") from exc
            except ZKError as exc:
                if "desynchronised" in str(exc):
                    self._kill()
                raise

    def _kill(self) -> None:
        if self._proc is not None:
            self._proc.kill()
            self._proc.wait()
            self._proc = None

    def close(self) -> None:
        with self._lock:
            self._kill()

    # ---- typed helpers ----
    def ping(self) -> bool:
        return bool(self.call("ping").get("pong"))

    def keygen(self) -> dict[str, str]:
        return self.call("keygen")

    def poseidon(self, inputs: list[str]) -> str:
        return self.call("poseidon", inputs=inputs)["hash"]

    def sign(self, private_key: str, message: str) -> dict[str, str]:
        return self.call("sign", privateKey=private_key, message=message)

    def merkle_root(self, leaves: list[str]) -> str:
        return self.call("merkleRoot", leaves=leaves, depth=TREE_DEPTH)["root"]

    def verify(self, public_signals: list[str], proof: dict[str, Any]) -> bool:
        return bool(self.call("verify", publicSignals=public_signals, proof=proof)["valid"])


_worker = ZKWorker()


def get_zk() -> ZKWorker:
    return _worker
