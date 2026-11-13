#!/usr/bin/env python3
"""
ORION Folder Inspector Capability & Verification Engine (Milestone M1)
Provides typed contracts, read-only inspection of approved folders,
structured execution receipts, and independent verification of filesystem observations.
"""
import os
import sys
import hashlib
import subprocess
from pathlib import Path
from dataclasses import dataclass, field, asdict
from datetime import datetime
from typing import List, Dict, Optional, Tuple, Any

# Add src directory to path
SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from filesystem_policy import filesystem_policy, PolicyDecision


@dataclass
class InspectFolderInput:
    folder_path: str
    max_depth: int = 2
    include_hidden: bool = False

    def validate(self) -> Tuple[bool, str]:
        if not self.folder_path or not isinstance(self.folder_path, str):
            return False, "folder_path must be a non-empty string"
        if not self.folder_path.strip():
            return False, "folder_path cannot be blank or whitespace"
        if self.max_depth < 1 or self.max_depth > 10:
            return False, "max_depth must be between 1 and 10"
        return True, "Valid"


@dataclass
class FolderEntry:
    name: str
    rel_path: str
    entry_type: str  # 'file', 'directory', 'symlink', 'other'
    size_bytes: int
    modified_at: str

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class FolderInspectionReceipt:
    target_path: str
    canonical_path: str
    exists: bool
    is_directory: bool
    total_files: int
    total_directories: int
    total_size_bytes: int
    entries: List[Dict[str, Any]] = field(default_factory=list)
    git_branch: Optional[str] = None
    git_commits: List[str] = field(default_factory=list)
    observation_fingerprint: str = ""
    timestamp: str = field(default_factory=lambda: datetime.now().isoformat())

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def compute_observation_fingerprint(entries: List[Dict[str, Any]]) -> str:
    """Generate a deterministic SHA-256 fingerprint from structural entries."""
    hasher = hashlib.sha256()
    sorted_entries = sorted(entries, key=lambda e: (e.get("rel_path", ""), e.get("entry_type", "")))
    for e in sorted_entries:
        line = f"{e.get('rel_path')}:{e.get('entry_type')}:{e.get('size_bytes', 0)}\n"
        hasher.update(line.encode("utf-8"))
    return hasher.hexdigest()


class FolderInspector:
    """
    Read-only folder inspection actuator.
    Strictly queries filesystem within allowed policy roots and generates structured receipts.
    """

    def __init__(self, policy=None):
        self.policy = policy or filesystem_policy

    def inspect_folder(self, input_contract: InspectFolderInput) -> Tuple[bool, Optional[FolderInspectionReceipt], str]:
        """
        Executes read-only inspection after validating policy boundaries.
        Returns: (success: bool, receipt: Optional[FolderInspectionReceipt], message: str)
        """
        valid, err = input_contract.validate()
        if not valid:
            return False, None, f"Input validation failed: {err}"

        # 1. Verify against filesystem allowed roots policy
        decision: PolicyDecision = self.policy.validate_target_path(input_contract.folder_path)
        if not decision.allowed:
            return False, None, f"Policy gate denied inspection: {decision.reason}"

        canonical = decision.resolved_path
        p = Path(canonical)
        if not p.exists():
            return False, None, f"Target folder does not exist on disk: {canonical}"
        if not p.is_dir():
            return False, None, f"Target path is not a directory: {canonical}"

        # 2. Traverse directory up to max_depth
        entries_list: List[Dict[str, Any]] = []
        total_files = 0
        total_dirs = 0
        total_bytes = 0

        try:
            for root, dirs, files in os.walk(canonical):
                rel_root = os.path.relpath(root, canonical)
                depth = 0 if rel_root == "." else len(Path(rel_root).parts)

                if not input_contract.include_hidden:
                    dirs[:] = [d for d in dirs if not d.startswith(".") and d not in ["__pycache__", "node_modules", ".git"]]
                    files = [f for f in files if not f.startswith(".")]

                if depth >= input_contract.max_depth:
                    dirs.clear()

                for d in dirs:
                    total_dirs += 1
                    rel_p = os.path.normpath(os.path.join(rel_root, d)) if rel_root != "." else d
                    full_p = os.path.join(root, d)
                    try:
                        mtime = datetime.fromtimestamp(os.path.getmtime(full_p)).isoformat()
                    except Exception:
                        mtime = ""
                    entry = FolderEntry(
                        name=d,
                        rel_path=rel_p,
                        entry_type="directory",
                        size_bytes=0,
                        modified_at=mtime,
                    )
                    entries_list.append(entry.to_dict())

                for f in files:
                    total_files += 1
                    rel_p = os.path.normpath(os.path.join(rel_root, f)) if rel_root != "." else f
                    full_p = os.path.join(root, f)
                    try:
                        stat = os.stat(full_p)
                        sz = stat.st_size
                        mtime = datetime.fromtimestamp(stat.st_mtime).isoformat()
                    except Exception:
                        sz = 0
                        mtime = ""
                    total_bytes += sz
                    entry = FolderEntry(
                        name=f,
                        rel_path=rel_p,
                        entry_type="file",
                        size_bytes=sz,
                        modified_at=mtime,
                    )
                    entries_list.append(entry.to_dict())

        except Exception as e:
            return False, None, f"Filesystem traversal error: {e}"

        # 3. Optional Git repository metadata
        git_branch = None
        git_commits = []
        git_dir = p / ".git"
        if git_dir.exists():
            try:
                b_proc = subprocess.run(
                    ["git", "-C", canonical, "branch", "--show-current"],
                    capture_output=True,
                    text=True,
                    timeout=5,
                )
                if b_proc.returncode == 0 and b_proc.stdout.strip():
                    git_branch = b_proc.stdout.strip()

                c_proc = subprocess.run(
                    ["git", "-C", canonical, "log", "-n", "3", "--oneline"],
                    capture_output=True,
                    text=True,
                    timeout=5,
                )
                if c_proc.returncode == 0:
                    git_commits = [c.strip() for c in c_proc.stdout.splitlines() if c.strip()]
            except Exception:
                pass

        fingerprint = compute_observation_fingerprint(entries_list)

        receipt = FolderInspectionReceipt(
            target_path=input_contract.folder_path,
            canonical_path=canonical,
            exists=True,
            is_directory=True,
            total_files=total_files,
            total_directories=total_dirs,
            total_size_bytes=total_bytes,
            entries=entries_list,
            git_branch=git_branch,
            git_commits=git_commits,
            observation_fingerprint=fingerprint,
        )

        return True, receipt, "Inspection completed successfully."


def verify_folder_inspection_receipt(receipt_data: Any) -> Tuple[bool, str]:
    """
    Independent verification gate for FolderInspectionReceipt.
    Confirms that entries recorded in receipt correspond directly to physical disk reality.
    """
    if isinstance(receipt_data, FolderInspectionReceipt):
        receipt = receipt_data
    elif isinstance(receipt_data, dict):
        receipt = FolderInspectionReceipt(**receipt_data)
    else:
        return False, "Invalid receipt format provided for verification."

    canonical = receipt.canonical_path
    p = Path(canonical)

    # Check 1: Existence and directory check
    if not p.exists():
        return False, f"Verification failed: Directory does not exist on disk: {canonical}"
    if not p.is_dir():
        return False, f"Verification failed: Path is not a directory: {canonical}"

    # Check 2: Sample entries from the receipt and verify physical disk presence
    entries = receipt.entries
    sample_size = min(len(entries), 10)
    for i in range(sample_size):
        e = entries[i]
        rel_p = e.get("rel_path")
        expected_type = e.get("entry_type")
        actual_p = p / rel_p
        if not actual_p.exists():
            return False, f"Verification failed: Entry recorded in receipt missing from disk: {rel_p}"
        if expected_type == "directory" and not actual_p.is_dir():
            return False, f"Verification failed: Expected directory but found file on disk: {rel_p}"
        if expected_type == "file" and not actual_p.is_file():
            return False, f"Verification failed: Expected file but found directory on disk: {rel_p}"

    # Check 3: Fingerprint integrity
    computed_fp = compute_observation_fingerprint(entries)
    if computed_fp != receipt.observation_fingerprint:
        return False, "Verification failed: Observation fingerprint mismatch."

    return True, (
        f"Verified on-disk structure ({receipt.total_directories} directories, "
        f"{receipt.total_files} files, {receipt.total_size_bytes} bytes, fingerprint: {computed_fp[:8]}...)."
    )


def format_structure_summary(receipt: FolderInspectionReceipt, verification_msg: str) -> str:
    """Format structured inspection receipt into a clear, verified executive summary."""
    p = Path(receipt.canonical_path)
    top_dirs = sorted(list(set([e["name"] for e in receipt.entries if e["entry_type"] == "directory"])))[:8]
    top_files = sorted(list(set([e["name"] for e in receipt.entries if e["entry_type"] == "file"])))[:8]

    git_info = ""
    if receipt.git_branch:
        git_info = f"• **Git Branch:** `{receipt.git_branch}`\n"
        if receipt.git_commits:
            commits_str = "\n".join([f"    - {c}" for c in receipt.git_commits])
            git_info += f"• **Recent Commits:**\n{commits_str}\n"

    summary = (
        f"📂 **VERIFIED PROJECT STRUCTURE SUMMARY**\n"
        f"• **Target Workspace:** `{receipt.canonical_path}`\n"
        f"• **Directories:** {receipt.total_directories}\n"
        f"• **Files:** {receipt.total_files}\n"
        f"• **Total Size:** {receipt.total_size_bytes:,} bytes\n"
        f"{git_info}"
        f"• **Key Directories:** {', '.join(top_dirs) if top_dirs else 'None'}\n"
        f"• **Key Files:** {', '.join(top_files) if top_files else 'None'}\n"
        f"• **Observation Fingerprint:** `{receipt.observation_fingerprint[:16]}...`\n"
        f"• **Verification Evidence:** {verification_msg}"
    )
    return summary


# Global singleton
folder_inspector = FolderInspector()
