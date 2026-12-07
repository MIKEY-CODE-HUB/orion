import os
import sys
import fcntl
from pathlib import Path

def ensure_single_instance(lock_name):
    """Ensure only one instance of the script runs at any time using an OS file lock."""
    if os.environ.get("ORION_TEST_MODE") == "1":
        return None

    lock_dir = Path.home() / ".openjarvis/.state/locks"
    try:
        lock_dir.mkdir(parents=True, exist_ok=True)
        lock_file_path = lock_dir / f"{lock_name}.lock"
        lock_file = open(lock_file_path, "w")
    except (PermissionError, OSError):
        fallback_dir = Path("/tmp/orion_locks")
        fallback_dir.mkdir(parents=True, exist_ok=True)
        lock_file_path = fallback_dir / f"{lock_name}.lock"
        lock_file = open(lock_file_path, "w")

    try:
        # Acquire an exclusive, non-blocking lock
        fcntl.flock(lock_file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        # Write current PID
        lock_file.write(f"{os.getpid()}\n")
        lock_file.flush()
        # Keep lock_file alive for the duration of the process
        return lock_file
    except (IOError, BlockingIOError):
        print(f"[{lock_name}] Another instance is already running (locked by {lock_file_path}). Exiting.", flush=True)
        sys.exit(0)
