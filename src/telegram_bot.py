#!/usr/bin/env python3
"""Owner-only Telegram long polling for the shared M10 assistant."""

import asyncio
import hashlib
import json
import logging
import os
import re
import time
import unicodedata
from pathlib import Path

import httpx
from anyio import to_thread

from assistant_memory import SECRET_PATTERN
from assistant_requests import AssistantTaskInput, ResearchInput
from assistant_service import configured_assistant_service
from document_extraction import MAX_UPLOAD
from permission_manager import PermissionTier, permission_manager
from singleton import ensure_single_instance
from telegram_state import binding_scope, configured_telegram_state

log = logging.getLogger(__name__)
TOKEN_PATTERN = re.compile(r"([1-9][0-9]{4,15}):[A-Za-z0-9_-]{20,100}")
TASK_ID = re.compile(r"m10_[0-9a-f]{32}")
DOCUMENT_TYPES = {".pdf", ".docx", ".md", ".txt"}
SECRET_LABEL = re.compile(r"\b(?:token|password|cookie|credential|authorization|secret|api[ _-]?key)\s*[:=]", re.I)
LOCAL_APPROVAL = "Approval required. Open Orion’s local dashboard on your Mac to review and decide."
HELP = (
    "Send a message for English or Hinglish conversation.\n"
    "/remember key=value • /update key=value • /recall key • /forget key\n"
    "Use preference:key for preferences.\n"
    "Upload PDF, DOCX, Markdown or TXT. /docs lists indexed files. /ask question searches them.\n"
    "/research public query • /source https://… question\n"
    "/task JSON steps • /tasks • /task_status id • /task_evidence id • /cancel id • /approvals"
)


class TelegramUnavailable(RuntimeError):
    pass


def valid_id(value):
    return type(value) is int and 0 < value < 2**52


def redact(text, secrets=()):
    result = []
    for line in str(text).split("\n"):
        normalized = unicodedata.normalize("NFKC", line)
        normalized = "".join(char for char in normalized if unicodedata.category(char) != "Cf")
        if SECRET_PATTERN.search(normalized) or SECRET_LABEL.search(normalized) or "-----BEGIN " in normalized:
            result.append("[redacted sensitive text]")
        elif any(secret and secret in normalized for secret in secrets):
            result.append("[redacted sensitive text]")
        else:
            result.append(line)
    return "\n".join(result)


def paginate(text):
    """Conservative UTF-16 limits also cover compound emoji and plain text."""
    pages, page, units = [], [], 0
    for char in text:
        width = 2 if ord(char) > 0xFFFF else 1
        if units + width > 3800:
            pages.append("".join(page))
            page, units = [], 0
            if len(pages) == 4:
                pages[-1] += "\n[Response truncated]"
                break
        page.append(char)
        units += width
    if page:
        pages.append("".join(page))
    return [f"({i}/{len(pages)}) {value}" for i, value in enumerate(pages, 1)] if len(pages) > 1 else pages


class TelegramTransport:
    """The fixed Telegram TLS origin is the only transport trust boundary."""

    def __init__(self, token, client):
        match = TOKEN_PATTERN.fullmatch(token)
        if not match:
            raise ValueError("Telegram token is missing or malformed")
        self.bot_id = int(match[1])
        self._token = token
        self.client = client

    async def _body(self, method, url, limit, timeout, payload=None):
        try:
            async with asyncio.timeout(timeout):
                async with self.client.stream(method, url, json=payload) as response:
                    if response.status_code != 200 or response.headers.get("Content-Encoding", "identity") != "identity":
                        raise TelegramUnavailable("Telegram service unavailable")
                    body = bytearray()
                    async for chunk in response.aiter_raw(8192):
                        if len(body) + len(chunk) > limit:
                            raise TelegramUnavailable("Telegram response exceeds limit")
                        body.extend(chunk)
                    return bytes(body)
        except (httpx.HTTPError, TimeoutError):
            # httpx errors can include the URL and credential.
            raise TelegramUnavailable("Telegram transport unavailable") from None

    async def api(self, method, fields, timeout=10):
        data = await self._body(
            "POST", f"https://api.telegram.org/bot{self._token}/{method}", 512 * 1024, timeout, fields,
        )
        try:
            obj = json.loads(data)
            if obj.get("ok") is not True:
                raise ValueError
            return obj["result"]
        except (ValueError, AttributeError, KeyError, RecursionError):
            raise TelegramUnavailable("Telegram rejected the request") from None

    async def poll(self, offset):
        updates = await self.api("getUpdates", {
            "offset": offset, "timeout": 20, "limit": 6, "allowed_updates": ["message"],
        }, timeout=27)
        if not isinstance(updates, list) or len(updates) > 6:
            raise TelegramUnavailable("Malformed Telegram update batch")
        return updates

    async def document(self, file_id):
        data = await self.api("getFile", {"file_id": file_id})
        path = data.get("file_path") if isinstance(data, dict) else None
        if (not isinstance(path, str) or len(path) > 256
                or not re.fullmatch(r"[A-Za-z0-9_-]+/[A-Za-z0-9][A-Za-z0-9_.-]*", path)):
            raise TelegramUnavailable("Unsafe Telegram file path")
        return await self._body("GET", f"https://api.telegram.org/file/bot{self._token}/{path}", MAX_UPLOAD, 18)

    async def send(self, chat_id, text):
        result = await self.api("sendMessage", {
            "chat_id": chat_id, "text": text, "link_preview_options": {"is_disabled": True},
        })
        if (not isinstance(result, dict) or not valid_id(result.get("message_id"))
                or not isinstance(result.get("chat"), dict) or result["chat"].get("id") != chat_id):
            raise TelegramUnavailable("Telegram delivery unconfirmed")
        return result["message_id"]


def authorized_message(update, binding):
    message = update.get("message")
    if not isinstance(message, dict):
        return None
    sender, chat = message.get("from"), message.get("chat")
    date = message.get("date")
    if (
        not isinstance(sender, dict) or not isinstance(chat, dict)
        or chat.get("type") != "private" or sender.get("is_bot") is not False
        or not valid_id(sender.get("id")) or not valid_id(chat.get("id"))
        or sender["id"] != binding["user_id"] or chat["id"] != binding["chat_id"]
        or "sender_chat" in message or "via_bot" in message or "forward_origin" in message
        or type(date) is not int or not max(int(binding["bound_at"]), time.time() - 3600) <= date <= time.time() + 60
    ):
        return None
    return message


def citations(result):
    lines = []
    for item in result.get("citations", result.get("web_citations", [])):
        if item.get("url"):
            lines.append(f"{item['url']} (retrieved {item.get('retrieved_at', 'unknown')})")
            lines.extend(item.get("snippets", []))
        else:
            page = f", page {item['page']}" if item.get("page") else ""
            section = f", section {item['section']}" if item.get("section") else ""
            lines.append(f"{item['name']}{page}{section}")
            lines.append(item["excerpt"])
    return "\n".join(lines)


def task_summary(task):
    lines = [f"Task {task['id']} — {task['status']}"]
    for child in task.get("children", []):
        receipt = child.get("receipt") or {}
        tool = receipt.get("tool_receipt") or {}
        label = f" ({tool['status']})" if tool.get("status") in {"VERIFIED", "BLOCKED", "NEEDS_RECONCILIATION"} else ""
        lines.append(f"{child['kind']}: {child['status']}{label}")
    if task["status"] == "awaiting_approval":
        lines.append(LOCAL_APPROVAL)
    return "\n".join(lines)


class TelegramAssistant:
    def __init__(self, service, state, transport):
        self.service, self.state, self.transport = service, state, transport

    async def dispatch(self, scope, message, request_key):
        await to_thread.run_sync(self.service.memory.require_session, scope)
        if "document" in message:
            upload = message["document"]
            if not isinstance(upload, dict):
                return "Malformed document upload."
            name, file_id, size = upload.get("file_name"), upload.get("file_id"), upload.get("file_size")
            if (
                not isinstance(name, str) or not 1 <= len(name) <= 180
                or name != Path(name).name or "\\" in name or any(ord(char) < 32 for char in name)
                or Path(name).suffix.lower() not in DOCUMENT_TYPES or type(size) is not int
                or not 0 < size <= MAX_UPLOAD or not isinstance(file_id, str)
                or not re.fullmatch(r"[A-Za-z0-9_-]{1,256}", file_id)
            ):
                return "Unsupported document. Upload PDF, DOCX, Markdown or TXT up to 5 MiB."
            data = await self.transport.document(file_id)
            indexed = await to_thread.run_sync(self.service.index, scope.principal, scope.project, name, data)
            return f"Indexed {indexed['name']} ({indexed['chunks']} chunks). Use /ask to search."
        text = message.get("text")
        if not isinstance(text, str) or not text.strip() or len(text) > 4096:
            return "Unsupported or malformed message. Use /help."
        text = text.strip()
        if not text.startswith("/task ") and redact(
            text, (scope.session_id, getattr(self.transport, "_token", "")),
        ) != text:
            return "Request rejected: credential-like text."
        if not text.startswith("/"):
            answer = await self.service.converse(scope, text)
            return (f"Model answer ({answer['model']})\n{answer['answer']}" if answer.get("answer")
                    else f"Conversation unavailable ({answer['status']}).")
        command, _, argument = text.partition(" ")
        argument = argument.strip()
        if command == "/status":
            return f"Shared assistant session is available for project {scope.project}."
        if command in {"/help", "/start"}:
            return HELP
        if command in {"/approve", "/resume", "/deny", "/approvals"}:
            return LOCAL_APPROVAL.replace("Approval required. ", "") if command != "/approvals" else await self.approvals(scope)
        if command in {"/remember", "/update", "/recall", "/forget"}:
            return await self.memory(scope, command, argument)
        if command == "/docs":
            docs = await to_thread.run_sync(self.service.list_documents, scope.principal, scope.project)
            return "\n".join(item["name"] for item in docs) or "No indexed documents."
        if command == "/ask":
            result = await to_thread.run_sync(self.service.conversation_documents, scope, argument)
            return f"Document lookup — {result['status']}\n{citations(result)}"
        if command in {"/research", "/source"}:
            url, _, question = argument.partition(" ") if command == "/source" else ("", "", argument)
            request = ResearchInput(question=question, public_query=question if not url else None,
                                    source_urls=[url] if url else [])
            result = await self.service.research(scope, request.question, request.public_query, request.source_urls, [])
            detail = citations(result)
            return f"Web research — {result['status']}\n{detail}" + (
                "\nExcerpts retrieved. Claims may require corroboration." if detail else ""
            )
        if command in {"/task", "/tasks", "/task_status", "/task_evidence", "/cancel"}:
            return await self.tasks(scope, command, argument, request_key)
        return "Unsupported command. Use /help."

    async def approvals(self, scope):
        rows = await to_thread.run_sync(self.service.supervisor.store.list_operations, scope)
        if not rows:
            return "No pending approvals."
        labels = [f"{row['task_id']}: {row['operation']['side_effect']}" for row in rows]
        return "\n".join([LOCAL_APPROVAL, *labels])

    async def memory(self, scope, command, argument):
        key, _, value = argument.partition("=")
        kind = "fact"
        if key.startswith("preference:"):
            kind, key = "preference", key.removeprefix("preference:")
        store = self.service.memory
        if command in {"/remember", "/update"}:
            record = await to_thread.run_sync(store.remember, scope, kind, key, value)
            return f"Saved {record['kind']} {record['key']}."
        if command == "/forget":
            await to_thread.run_sync(store.forget, scope, kind, key)
            return "Memory forgotten."
        result = await to_thread.run_sync(self.service.recall_memory, scope, kind, key)
        record = result.get("record")
        return f"{record['key']}: {record['value']}" if record else "Memory unavailable."

    async def tasks(self, scope, command, argument, request_key):
        supervisor = self.service.supervisor
        if command == "/task":
            steps = json.loads(argument)
            request = AssistantTaskInput(request_key=request_key, steps=steps)
            if any(step.kind not in {"research", "documents"} or step.tool or step.arguments is not None
                   for step in request.steps):
                return "Telegram task creation supports read-only research and documents."
            for step in request.steps:
                for value in (step.question, step.public_query or "", *step.source_urls):
                    if redact(value, (scope.session_id, getattr(self.transport, "_token", ""))) != value:
                        return "Request rejected: credential-like task text."
            result = await to_thread.run_sync(
                supervisor.create, scope, [step.model_dump() for step in request.steps], request_key,
            )
        elif command == "/tasks":
            tasks = await to_thread.run_sync(supervisor.store.list, scope)
            return "\n\n".join(task_summary(task) for task in tasks) or "No tasks."
        elif not TASK_ID.fullmatch(argument):
            return "Provide a valid task ID."
        elif command == "/cancel":
            result = await to_thread.run_sync(supervisor.store.cancel, scope, argument)
        else:
            result = await to_thread.run_sync(supervisor.store.inspect, scope, argument)
            if command == "/task_evidence":
                return task_summary(result) + "\n" + citations({"citations": result.get("evidence", (result.get("receipt") or {}).get("evidence", []))})
        return task_summary(result)

    async def cycle(self):
        binding = await to_thread.run_sync(self.state.binding)
        if not binding or binding["bot_id"] != self.transport.bot_id:
            return False
        await self.deliver(binding)
        offset = await to_thread.run_sync(self.state.offset, binding["bot_id"])
        updates = await self.transport.poll(offset)
        updates = sorted(
            (update for update in updates if isinstance(update, dict) and valid_id(update.get("update_id"))),
            key=lambda update: update["update_id"],
        )
        for update in updates:
            allowed = permission_manager.is_authorized("telegram.remote", PermissionTier.CRITICAL)[0]
            message = authorized_message(update, binding) if allowed else None
            update_id = update["update_id"]
            claim = await to_thread.run_sync(self.state.claim, binding["bot_id"], update_id, binding, message is not None)
            if claim is None:
                continue
            correlation = hashlib.sha256(f"{binding['generation']}:{update_id}".encode()).hexdigest()[:32]
            try:
                async with asyncio.timeout(32):
                    reply = ("Rate limit reached. Try again shortly." if claim == "limited"
                             else await self.dispatch(binding_scope(binding), message, correlation))
            except LookupError:
                reply = "Requested session or resource is unavailable."
            except (ValueError, RecursionError):
                reply = "Request rejected: invalid input or sensitive text."
            except (TimeoutError, TelegramUnavailable):
                reply = "Operation timed out or its provider is unavailable."
            except Exception:
                log.warning("Telegram assistant request failed correlation=%s", correlation)
                reply = "Assistant operation unavailable."
            cleaned = redact(reply, (binding["session_id"], getattr(self.transport, "_token", "")))
            await to_thread.run_sync(
                self.state.complete, binding, update_id, paginate(f"{cleaned}\nReference: {correlation[:12]}"),
            )
            await self.deliver(binding)
        return True

    async def deliver(self, binding):
        for _ in range(4):
            if not permission_manager.is_authorized("telegram.remote", PermissionTier.CRITICAL)[0]:
                return
            row = await to_thread.run_sync(self.state.next_response, binding)
            if row is None:
                return
            try:
                message_id = await self.transport.send(binding["chat_id"], row["text"])
            except TelegramUnavailable:
                await to_thread.run_sync(self.state.delivered, row["response_id"], None)
                raise
            await to_thread.run_sync(self.state.delivered, row["response_id"], message_id)


async def main():
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    if os.environ.get("ORION_TEST_MODE") == "1" or not TOKEN_PATTERN.fullmatch(token):
        log.warning("Telegram disabled: use a protected runtime bot credential outside test mode")
        return
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
    lock = ensure_single_instance("telegram_bot")
    state = configured_telegram_state()
    async with httpx.AsyncClient(trust_env=False, follow_redirects=False,
                                 headers={"Accept-Encoding": "identity"}) as client:
        transport = TelegramTransport(token, client)
        await to_thread.run_sync(state.recover, transport.bot_id)
        adapter = TelegramAssistant(configured_assistant_service(), state, transport)
        delay, cleanup_at = 2, 0.0
        while True:
            try:
                if time.monotonic() >= cleanup_at:
                    await to_thread.run_sync(state.prune)
                    cleanup_at = time.monotonic() + 3600
                await to_thread.run_sync(permission_manager.load)
                active = await adapter.cycle()
                delay = 2
                await asyncio.sleep(0.25 if active else 10)
            except Exception:
                log.warning("Telegram poll unavailable; retrying with backoff")
                await asyncio.sleep(delay)
                delay = min(delay * 2, 60)


if __name__ == "__main__":
    logging.basicConfig(level=logging.WARNING)
    asyncio.run(main())
