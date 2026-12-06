#!/usr/bin/env python3
"""Demonstrate exact, single-use approval using a disposable linked Git worktree."""

import hashlib
import json
import os
import subprocess
import tempfile
import time
from pathlib import Path
from uuid import uuid4

from demo_m10_memory import dashboard

PREFIX = "/api/m10/assistant"


def fixture_workspace(state):
    repo = state / "repo"
    workspace = state / "worktree"
    env = {"PATH": os.defpath, "HOME": str(state), "GIT_CONFIG_NOSYSTEM": "1"}

    def git(*args):
        subprocess.run(
            ["/usr/bin/git", "-c", "core.hooksPath=/dev/null", "-c", "user.name=ORION Fixture",
             "-c", "user.email=fixture@example.invalid", *args],
            env=env, check=True, capture_output=True, timeout=10,
        )

    git("init", str(repo))
    git("-C", str(repo), "commit", "--allow-empty", "-m", "scratch baseline")
    git("-C", str(repo), "worktree", "add", "--detach", str(workspace), "HEAD")
    return workspace.resolve()


def task_body(filename, content):
    return {
        "request_key": uuid4().hex,
        "steps": [{
            "node": "write", "kind": "write", "question": "Save the reviewed plain-text artifact",
            "tool": "workspace.create_text", "arguments": {"filename": filename, "content": content},
        }],
    }


def main():
    with tempfile.TemporaryDirectory(prefix="orion-approval-demo-") as temp:
        state = Path(temp).resolve()
        workspace = fixture_workspace(state)
        os.environ["ORION_M10_WRITE_WORKSPACES"] = json.dumps({"default_principal": {"personal": str(workspace)}})
        text = "Approved local artifact.\n"
        with dashboard(state) as client:
            session = client.post(PREFIX + "/sessions").raise_for_status().json()["session_id"]
            params = {"session_id": session}
            task = client.post(PREFIX + "/tasks", params=params, json=task_body("approved.txt", text)).raise_for_status().json()
            operation = task["children"][0]["id"]
            assert task["status"] == "awaiting_approval" and not (workspace / "approved.txt").exists()
            path = f"{PREFIX}/approvals/{operation}"
            before = client.get(path, params=params).raise_for_status().json()

        with dashboard(state) as client:
            preview = client.get(path, params=params).raise_for_status().json()
            assert preview == before and preview["operation"]["arguments"]["content"] == text
            print("Restored pending preview:", json.dumps({
                "preview_sha256": preview["preview_sha256"], "operation": preview["operation"],
            }), flush=True)
            grant = client.post(path + "/decision", params=params, json={
                "decision": "approve", "preview_sha256": preview["preview_sha256"],
            }).raise_for_status().json()["grant"]
            assert not (workspace / "approved.txt").exists()
            client.post(path + "/resume", params=params, json={"grant": grant}).raise_for_status()
            assert client.post(path + "/resume", params=params, json={"grant": grant}).status_code == 409
            until = time.monotonic() + 10
            while time.monotonic() < until:
                report = client.get(f"{PREFIX}/tasks/{task['id']}", params=params).raise_for_status().json()
                if report["status"] in {"succeeded", "failed"}:
                    break
                time.sleep(0.15)
            receipt = report["children"][0]["receipt"]["tool_receipt"]
            assert report["status"] == "succeeded" and report["children"][0]["attempt"] == 1, report
            data = (workspace / "approved.txt").read_bytes()
            assert data == text.encode() and hashlib.sha256(data).hexdigest() == receipt["artifact"]["sha256"]
            print("Verified single execution:", json.dumps(receipt), flush=True)

            denied = client.post(PREFIX + "/tasks", params=params, json=task_body("denied.txt", text)).raise_for_status().json()
            deny_path = f"{PREFIX}/approvals/{denied['children'][0]['id']}"
            preview = client.get(deny_path, params=params).raise_for_status().json()
            decision = client.post(deny_path + "/decision", params=params, json={
                "decision": "deny", "preview_sha256": preview["preview_sha256"],
            }).raise_for_status().json()
            assert decision["status"] == "denied" and not (workspace / "denied.txt").exists()
            print("Denied operation left no artifact. Replaying the first grant returned HTTP 409.")


if __name__ == "__main__":
    main()
