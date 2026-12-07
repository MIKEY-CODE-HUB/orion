"""Registered M10 tools, exact previews and restricted local artifact handling."""

import hashlib
import json
import os
import re
import stat
import time
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

import antigravity_bridge
from assistant_memory import validate_private_text
from capability_expansion import OSSandboxDriver
from permission_manager import PermissionTier, permission_manager


class SideEffect(StrEnum):
    READ_ONLY = "READ_ONLY"
    WORKSPACE_WRITE = "WORKSPACE_WRITE"
    EXTERNAL_MESSAGE = "EXTERNAL_MESSAGE"
    PUBLISH = "PUBLISH"
    DESTRUCTIVE = "DESTRUCTIVE"
    CREDENTIAL_CHANGE = "CREDENTIAL_CHANGE"
    HIGH_RISK = "HIGH_RISK"


class ToolInput(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class CreateText(ToolInput):
    filename: str = Field(pattern=r"^[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}\.txt$")
    content: str = Field(min_length=1, max_length=2048)


class EngineeringPatch(ToolInput):
    filename: str = Field(pattern=r"^[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}\.(py|js|ts)$")
    instruction: str = Field(min_length=1, max_length=400)


class ToolReceipt(ToolInput):
    status: Literal["VERIFIED", "BLOCKED", "NEEDS_RECONCILIATION"]
    tool: str
    reason: str | None = None
    sandbox: str
    artifact: dict[str, str | int] | None = None
    exit_status: int | None = None
    checks: list[str] = Field(default_factory=list)


@dataclass(frozen=True)
class Tool:
    kind: str
    arguments: type[ToolInput]
    side_effect: SideEffect
    timeout: int
    policy: str
    idempotency: str


TOOLS = {
    "workspace.create_text": Tool("write", CreateText, SideEffect.WORKSPACE_WRITE, 5,
                                  "filesystem.write", "exclusive_create_no_retry"),
    "engineering.patch": Tool("engineering", EngineeringPatch, SideEffect.WORKSPACE_WRITE, 5,
                              "filesystem.write", "no_retry"),
}
# Research and document specialists retain the Slice 4 read-only schemas and dispatcher.
# External messages, publishing, destructive operations and credential changes have no dispatch entries.


class ToolBlocked(ValueError):
    pass


def canonical_digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()).hexdigest()


def _configured_workspace(scope):
    try:
        value = json.loads(os.environ.get("ORION_M10_WRITE_WORKSPACES", "{}"))[scope.principal][scope.project]
        path = Path(value)
        if (not path.is_absolute() or path != path.resolve(strict=True) or
                any(part.casefold() in {".openjarvis", ".ssh", ".aws", "keychains", ".git"} for part in path.parts)):
            raise ValueError
        return path
    except (KeyError, TypeError, ValueError, OSError):
        raise ToolBlocked("workspace_not_configured_or_unsafe") from None


def _directory_fd(path):
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    fd = os.open("/", flags)
    try:
        for part in path.parts[1:]:
            child = os.open(part, flags, dir_fd=fd)
            os.close(fd)
            fd = child
        return fd
    except BaseException:
        os.close(fd)
        raise


def _metadata(path):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise ToolBlocked("invalid_worktree_metadata")
        with os.fdopen(os.dup(fd), "rb") as stream:
            value = stream.read(4097)
        if len(value) > 4096:
            raise ToolBlocked("invalid_worktree_metadata")
        return value.decode().strip()
    finally:
        os.close(fd)


def _workspace_identity(path, fd):
    info = os.fstat(fd)
    if info.st_uid != os.geteuid() or info.st_mode & 0o022:
        raise ToolBlocked("workspace_permissions_unsafe")
    # A real linked worktree has a .git pointer and a Git-managed backlink.
    marker = path / ".git"
    pointer = _metadata(marker)
    if not pointer.startswith("gitdir: "):
        raise ToolBlocked("linked_worktree_required")
    admin = (path / pointer[8:]).resolve(strict=True)
    common = (admin / _metadata(admin / "commondir")).resolve(strict=True)
    if (admin.parent != common / "worktrees" or common.name != ".git" or
            (admin / _metadata(admin / "gitdir")).resolve(strict=True) != marker or
            path == common.parent or os.stat(path, follow_symlinks=False).st_ino != info.st_ino):
        raise ToolBlocked("linked_worktree_required")
    return {"path": str(path), "device": info.st_dev, "inode": info.st_ino,
            "git_admin": str(admin), "git_common": str(common)}


def _normalized(tool, raw):
    try:
        args = tool.arguments.model_validate(raw).model_dump()
        for key, value in args.items():
            validate_private_text(value, 2048)
        if "content" in args and len(args["content"].encode()) > 2048:
            raise ValueError
        return args
    except (ValidationError, ValueError):
        raise ToolBlocked("invalid_or_sensitive_tool_arguments") from None


def preview_operation(scope, kind, name, raw):
    tool = TOOLS.get(name)
    if not tool or tool.kind != kind:
        raise ToolBlocked("tool_not_registered_for_operation")
    args = _normalized(tool, raw)
    path = _configured_workspace(scope)
    try:
        fd = _directory_fd(path)
        try:
            workspace = _workspace_identity(path, fd)
        finally:
            os.close(fd)
    except (OSError, ValueError) as exc:
        if isinstance(exc, ToolBlocked):
            raise
        raise ToolBlocked("linked_worktree_required") from None
    return {
        "tool": name, "project": scope.project, "workspace": workspace, "arguments": args,
        "argument_sha256": canonical_digest(args), "side_effect": tool.side_effect.value,
        "timeout_seconds": tool.timeout, "idempotency": tool.idempotency,
        "approval_policy": "single_use_local_owner", "permission": tool.policy,
    }


def tool_state(name, status, reason=None, *, artifact=None, checks=()):
    return ToolReceipt(
        tool=name, status=status, reason=reason, artifact=artifact, checks=list(checks),
        sandbox="not_applicable_trusted_data_only" if artifact else "no_code_executed",
    ).model_dump()


def execute_operation(scope, preview, deadline):
    """Apply the fixed create-only data primitive. Generated code has no unsafe fallback."""
    name = preview["tool"]
    tool = TOOLS.get(name)
    if tool is None:
        return tool_state(name, "BLOCKED", "tool_unregistered")
    if antigravity_bridge.is_emergency_stop_active():
        return tool_state(name, "BLOCKED", "emergency_stop_active")
    if not permission_manager.is_authorized(tool.policy, PermissionTier.SENSITIVE)[0]:
        return tool_state(name, "BLOCKED", "permission_revoked")
    try:
        current = preview_operation(scope, tool.kind, name, preview["arguments"])
        if canonical_digest(current) != canonical_digest(preview):
            raise ToolBlocked("approved_workspace_or_arguments_changed")
    except ToolBlocked as exc:
        return tool_state(name, "BLOCKED", str(exc))

    if name == "engineering.patch":
        # M8's existing production gate is necessary but does not certify M6's provider subprocess.
        if not OSSandboxDriver.is_production_sandbox_validated():
            return tool_state(name, "BLOCKED", "BLOCKED_PRODUCTION_SANDBOX_DISABLED")
        return tool_state(name, "BLOCKED", "BLOCKED_RESTRICTED_M6_HANDOFF_UNAVAILABLE")

    args = current["arguments"]
    filename, data = args["filename"], args["content"].encode()
    opened = False
    try:
        path = Path(current["workspace"]["path"])
        fd = _directory_fd(path)
        try:
            if _workspace_identity(path, fd) != preview["workspace"]:
                raise ToolBlocked("approved_workspace_or_arguments_changed")
            if time.time() >= deadline or antigravity_bridge.is_emergency_stop_active():
                raise ToolBlocked("expired_or_emergency_stop")
            create_flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
            out = os.open(filename, create_flags, 0o600, dir_fd=fd)
            opened = True
            with os.fdopen(out, "wb") as stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
                written = os.fstat(stream.fileno())
            os.fsync(fd)
            check = os.open(filename, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
            with os.fdopen(check, "rb") as stream:
                observed = os.fstat(stream.fileno())
                same_file = stat.S_ISREG(observed.st_mode) and (observed.st_dev, observed.st_ino) == (written.st_dev, written.st_ino)
                if not same_file or stream.read(len(data) + 1) != data:
                    raise OSError("artifact verification failed")
        finally:
            os.close(fd)
    except FileExistsError:
        return tool_state(name, "BLOCKED", "target_exists")
    except (OSError, ToolBlocked):
        return tool_state(name, "NEEDS_RECONCILIATION" if opened else "BLOCKED",
                          "artifact_outcome_unknown" if opened else "workspace_or_policy_changed")
    if time.time() >= deadline:
        return tool_state(name, "NEEDS_RECONCILIATION", "tool_deadline_elapsed_after_write")
    return tool_state(name, "VERIFIED", artifact={
        "path": filename, "change": "created", "size_bytes": len(data), "sha256": hashlib.sha256(data).hexdigest(),
    }, checks=("exclusive_create", "fsync", "independent_descriptor_readback"))
