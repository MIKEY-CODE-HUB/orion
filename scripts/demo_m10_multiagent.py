#!/usr/bin/env python3
"""Run the authenticated M10 supervisor with a local document and a public RFC."""

import argparse
import json
import tempfile
import time
from pathlib import Path
from uuid import uuid4

from demo_m10_memory import dashboard

PREFIX = "/api/m10/assistant"
QUESTION = "What is .test recommended for in DNS?"
SOURCE = "https://www.rfc-editor.org/rfc/rfc2606.txt"


def run_demo(state, documents_only):
    with dashboard(state) as client:
        session = client.post(PREFIX + "/sessions").raise_for_status().json()["session_id"]
        document = client.post(
            "/api/m10/documents", params={"name": "project-note.md"},
            content=b"# Test DNS\nOur project tests use .test as recommended for DNS testing.",
        ).raise_for_status().json()["document_id"]
        params = {"session_id": session}
        steps = [{"node": "notes", "kind": "documents", "question": QUESTION, "document_ids": [document]}]
        if not documents_only:
            steps.append({"node": "standards", "kind": "research", "question": QUESTION, "source_urls": [SOURCE]})
        accepted = client.post(PREFIX + "/tasks", params=params, json={
            "request_key": uuid4().hex, "steps": steps,
        }).raise_for_status().json()
        task_url = f"{PREFIX}/tasks/{accepted['id']}"
        until = time.monotonic() + 35
        while True:
            task = client.get(task_url, params=params).raise_for_status().json()
            if task["status"] in {"succeeded", "failed", "cancelled"}:
                break
            if time.monotonic() >= until:
                raise RuntimeError("Demo task exceeded polling deadline")
            time.sleep(0.25)

        assert any(citation["kind"] == "document" and citation["section"] == "Test DNS"
                   for citation in task["evidence"]), task
        assert all(child["correlation_id"] == task["correlation_id"] for child in task["children"])
        assert task["model_calls"] == 0 and not task["verified_action"]
        if task["status"] == "succeeded" and not documents_only:
            assert any(citation["kind"] == "web" for citation in task["evidence"]), task

    with dashboard(state) as client:
        restored = client.get(task_url, params=params).raise_for_status().json()
        assert restored == task
    print(json.dumps({"restored_after_restart": True, "task": task}, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--documents-only", action="store_true", help="Run restart demonstration without public egress")
    options = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="orion-supervisor-demo-") as target:
        run_demo(Path(target), options.documents_only)


if __name__ == "__main__":
    main()
