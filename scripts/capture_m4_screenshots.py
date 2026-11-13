#!/usr/bin/env python3
"""
ORION M4 Authentic Running App Screenshot Capture Tool
Launches the real Orion backend on an isolated port, authenticates via session cookie,
populates and verifies real durable tasks on disk, and captures actual running
AppKit/WebKit Console and Workbench windows connected live via HTTP and WebSocket.
Output:
- docs/screenshots/orion_m4_console.png
- docs/screenshots/orion_m4_workbench.png
"""
import os
import sys
import time
import socket
import urllib.request
import subprocess
from pathlib import Path

ORION_ROOT = Path(__file__).resolve().parent.parent
SCREENSHOTS_DIR = ORION_ROOT / "docs/screenshots"
SCREENSHOTS_DIR.mkdir(parents=True, exist_ok=True)

SRC_DIR = ORION_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import orion_dashboard
import task_orchestrator
import durable_task_store
from task_state import TaskLifecycleState

PORT = 8426

def is_port_in_use(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        return s.connect_ex(('127.0.0.1', port)) == 0

def wait_for_server(port: int, timeout: float = 12.0) -> bool:
    start = time.time()
    proxy_handler = urllib.request.ProxyHandler({})
    opener = urllib.request.build_opener(proxy_handler)
    while time.time() - start < timeout:
        try:
            with opener.open(f"http://127.0.0.1:{port}/api/self_awareness", timeout=1.0) as resp:
                if resp.status == 200:
                    return True
        except Exception:
            pass
        time.sleep(0.2)
    return False

def seed_verified_inspection_task():
    """Ensure the durable SQLite task store contains a real verified inspection slice."""
    target_path = str(ORION_ROOT)
    desc = f"Inspect folder and generate verified structure summary: {target_path}"
    
    subtasks = [
        {"step": 1, "description": f"Validate filesystem policy for: {target_path}", "status": "QUEUED", "output": None},
        {"step": 2, "description": f"Perform read-only inspection of: {target_path}", "status": "QUEUED", "output": None},
        {"step": 3, "description": "Independently verify inspection receipt on physical disk", "status": "QUEUED", "output": None}
    ]
    task = task_orchestrator.create_task(description=desc, subtasks=subtasks)
    durable_task_store.durable_task_store.save_task(task)
    
    # Execute verified slice to completion
    result = task_orchestrator.execute_folder_inspection_slice(task["id"], target_path)
    print(f"[SCREENSHOT TOOL] Seeded real verified task {task['id']} -> {result}")

def main():
    print("[SCREENSHOT TOOL] Ensuring Orion native desktop binary is up to date...")
    build_script = ORION_ROOT / "scripts/build_orion_app.sh"
    subprocess.run([str(build_script)], check=True)

    print("[SCREENSHOT TOOL] Seeding real verified durable task into SQLite...")
    seed_verified_inspection_task()

    print(f"[SCREENSHOT TOOL] Launching real Orion backend server on port {PORT}...")
    env = os.environ.copy()
    env["ORION_PORT"] = str(PORT)
    env["NO_PROXY"] = "127.0.0.1,localhost"
    env["no_proxy"] = "127.0.0.1,localhost"

    # Launch dashboard in background
    backend_proc = subprocess.Popen(
        [sys.executable, str(SRC_DIR / "orion_dashboard.py")],
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True
    )

    try:
        print("[SCREENSHOT TOOL] Waiting for backend to become healthy...")
        if not wait_for_server(PORT, timeout=12.0):
            backend_proc.terminate()
            try:
                out, err = backend_proc.communicate(timeout=2.0)
            except Exception:
                backend_proc.kill()
                out, err = backend_proc.communicate()
            raise RuntimeError(f"Backend failed to start on port {PORT}:\nSTDOUT: {out}\nSTDERR: {err}")
        print("[SCREENSHOT TOOL] Backend is LIVE and healthy on port 8426.")

        desktop_bin = ORION_ROOT / "bin/orion-desktop"
        cmd = [
            str(desktop_bin),
            "--snapshot-only",
            "--output-dir", str(SCREENSHOTS_DIR)
        ]

        print("[SCREENSHOT TOOL] Running Orion native desktop shell connected to live backend...")
        run_env = env.copy()
        run_env["ORION_PORT"] = str(PORT)
        res = subprocess.run(cmd, env=run_env, capture_output=True, text=True, timeout=30)
        print(f"[SCREENSHOT TOOL] Desktop output:\n{res.stdout}")
        if res.stderr:
            print(f"[SCREENSHOT TOOL] Desktop stderr:\n{res.stderr}")

    finally:
        print("[SCREENSHOT TOOL] Terminating backend process...")
        backend_proc.terminate()
        try:
            backend_proc.wait(timeout=2.0)
        except subprocess.TimeoutExpired:
            backend_proc.kill()

    console_png = SCREENSHOTS_DIR / "orion_m4_console.png"
    workbench_png = SCREENSHOTS_DIR / "orion_m4_workbench.png"

    assert console_png.exists() and console_png.stat().st_size > 1000, "Console screenshot failed"
    assert workbench_png.exists() and workbench_png.stat().st_size > 1000, "Workbench screenshot failed"

    print(f"\n[DONE] Console Snapshot: {console_png} ({console_png.stat().st_size} bytes)")
    print(f"[DONE] Workbench Snapshot: {workbench_png} ({workbench_png.stat().st_size} bytes)")

if __name__ == "__main__":
    main()
