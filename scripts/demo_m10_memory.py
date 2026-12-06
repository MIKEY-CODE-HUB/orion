#!/usr/bin/env python3
"""Exercise authenticated memory through two real dashboard processes."""

import argparse
import os
import socket
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]


@contextmanager
def dashboard(state):
    env = os.environ.copy()
    env.update({
        "HOME": str(state),
        "ORION_MEMORY_DB": str(state / "legacy.sqlite3"),
        "ORION_ASSISTANT_MEMORY_DB": str(state / "assistant.sqlite3"),
        "ORION_ASSISTANT_TASK_DB": str(state / "tasks.sqlite3"),
        "ORION_DOCUMENT_DB": str(state / "documents.sqlite3"),
    })
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
        listener.listen()
        process = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "--app-dir", "src", "orion_dashboard:app",
             "--fd", str(listener.fileno()), "--log-level", "warning", "--no-access-log"],
            cwd=ROOT, env=env, pass_fds=(listener.fileno(),),
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
    try:
        with httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=25, trust_env=False) as client:
            end = time.monotonic() + 10
            while time.monotonic() < end and process.poll() is None:
                try:
                    client.get("/health", timeout=0.4).raise_for_status()
                    break
                except httpx.TransportError:
                    time.sleep(0.1)
            else:
                raise RuntimeError("Scratch dashboard did not start")
            auth_file = state / ".openjarvis/.state/dashboard_token"
            client.headers["X-Orion-Token"] = auth_file.read_text().strip()
            yield client
    finally:
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=5)


def demo(use_model=False):
    prefix = "/api/m10/assistant"
    preference = {"kind": "preference", "key": "reply_style"}
    with tempfile.TemporaryDirectory(prefix="orion-memory-demo-") as temp:
        state = Path(temp)
        with dashboard(state) as client:
            session = client.post(prefix + "/sessions").raise_for_status().json()["session_id"]
            params = {"session_id": session}
            initial = client.put(prefix + "/memory", params=params, json={
                **preference, "value": "concise",
            }).raise_for_status().json()
            assert initial["value"] == "concise"
            print("Remembered reply_style=concise.", flush=True)
            if use_model:
                answer = client.post(prefix + "/conversation", params=params, json={
                    "message": "Briefly explain what a SQLite transaction does.",
                })
                receipt = answer.json()
                if answer.status_code != 200:
                    raise RuntimeError(f"Local conversation failed: {receipt.get('status')}")
                assert receipt["answer"] and receipt["model_calls"] == 1
                assert not receipt["verified_tool_result"] and receipt["delegated_tasks"] == 0
                print(f"Real local conversation returned a reply from {receipt['model']}.", flush=True)

        with dashboard(state) as client:
            recalled = client.post(prefix + "/recall", params=params, json=preference).raise_for_status().json()
            assert recalled["record"] == initial and recalled["model_calls"] == 0
            print("Restarted the dashboard and recalled the original preference.", flush=True)
            if use_model:
                history = client.get(prefix + "/history", params=params).raise_for_status().json()
                assert len(history) == 1 and history[0]["request_id"] == receipt["request_id"]
                print("Real model turn remained in session history after restart.", flush=True)

            updated = client.put(prefix + "/memory", params=params, json={
                **preference, "value": "detailed",
            }).raise_for_status().json()
            assert updated["value"] == "detailed" and updated["created_at"] == initial["created_at"]
            assert client.get(prefix + "/memory", params=params).raise_for_status().json() == [updated]
            current = client.post(prefix + "/recall", params=params, json=preference).raise_for_status().json()
            assert current["record"] == updated
            print("Updated to detailed and confirmed a single active value.", flush=True)

            client.request("DELETE", prefix + "/memory", params=params, json=preference).raise_for_status()
            forgotten = client.post(prefix + "/recall", params=params, json=preference).raise_for_status().json()
            assert forgotten["status"] == "memory_unavailable" and forgotten["record"] is None
            print("Forgot the preference. Recall returned memory_unavailable.", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--with-model", action="store_true", help="Also exercise a running loopback Ollama provider")
    demo(parser.parse_args().with_model)
