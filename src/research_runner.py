"""Run public research in a disposable process with an absolute wall deadline."""

import asyncio
import json
import os
import subprocess
import sys
from pathlib import Path

from research_worker import WALL_SECONDS

WORKER = Path(__file__).with_name("research_worker.py")
COMMAND = (sys.executable, "-E", "-s", str(WORKER))
def worker_environment():
    # Preserve operator-configured certificate trust without passing proxy or auth settings.
    return {"PATH": os.defpath} | {
        key: os.environ[key] for key in ("SSL_CERT_FILE", "SSL_CERT_DIR") if os.environ.get(key)
    }


def _result(output):
    return json.loads(output)


def run_research_sync(payload):
    completed = subprocess.run(
        COMMAND, input=json.dumps(payload).encode(), env=worker_environment(), timeout=WALL_SECONDS,
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=True,
    )
    return _result(completed.stdout)


async def run_research(payload):
    process = None
    try:
        async with asyncio.timeout(WALL_SECONDS):
            process = await asyncio.create_subprocess_exec(
                *COMMAND, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL, env=worker_environment(),
            )
            output, _ = await process.communicate(json.dumps(payload).encode())
            if process.returncode:
                raise RuntimeError("Research worker failed")
            return _result(output)
    finally:
        if process is not None and process.returncode is None:
            try:
                process.kill()
            except ProcessLookupError:
                pass
            await process.wait()
