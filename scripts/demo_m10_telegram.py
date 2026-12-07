#!/usr/bin/env python3
"""Offline Telegram transport demo with a real shared assistant and SQLite state."""

import asyncio
import json
import os
import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from assistant_service import AssistantService
from demo_m10_memory import dashboard
from telegram_bot import TelegramAssistant, TelegramTransport
from telegram_state import TelegramState

BOT_ID, OWNER_ID = 123456, 7654321
FIXTURE_TOKEN = f"{BOT_ID}:" + "offline_fixture_not_a_credential"
DOCUMENT = b"The Aurora launch date is Thursday."


def fixture_update(update_id, *, text=None, document=None, sender=OWNER_ID):
    message = {
        "date": int(time.time()), "from": {"id": sender, "is_bot": False},
        "chat": {"id": OWNER_ID, "type": "private"},
    }
    if text:
        message["text"] = text
    if document:
        message["document"] = document
    return {"update_id": update_id, "message": message}


async def run(state, session_id):
    service = AssistantService(state / "documents.sqlite3", state / "assistant.sqlite3", state / "tasks.sqlite3")
    journal = TelegramState(state / "telegram.sqlite3")
    outbox = []
    updates = [
        fixture_update(1, text="/remember office=Untrusted", sender=123),
        fixture_update(2, text="/remember office=Kochi"),
        fixture_update(3, text="/recall office"),
        fixture_update(4, document={"file_id": "fixture", "file_name": "launch.txt", "file_size": len(DOCUMENT)}),
        fixture_update(5, text="/ask What is the Aurora launch date?"),
        fixture_update(6, text="/approve forged"),
    ]

    def fixture(request):
        assert request.url.host == "api.telegram.org"
        method = request.url.path.split("/")[-1]
        if method == "getUpdates":
            body = json.dumps({"ok": True, "result": updates}).encode()
        elif method == "getFile":
            body = b'{"ok":true,"result":{"file_path":"documents/file_1.txt"}}'
        elif method == "file_1.txt":
            body = DOCUMENT
        elif method == "sendMessage":
            payload = json.loads(request.content)
            assert payload["chat_id"] == OWNER_ID and "parse_mode" not in payload
            outbox.append(payload["text"])
            body = json.dumps({"ok": True, "result": {
                "message_id": len(outbox), "chat": {"id": OWNER_ID},
            }}).encode()
        else:
            raise AssertionError("Unexpected transport method")
        return httpx.Response(200, stream=httpx.ByteStream(body))

    assert journal.binding()["session_id"] == session_id
    async with httpx.AsyncClient(transport=httpx.MockTransport(fixture), trust_env=False) as client:
        transport = TelegramTransport(FIXTURE_TOKEN, client)
        with patch("telegram_bot.permission_manager.is_authorized", return_value=(True, "")):
            await TelegramAssistant(service, journal, transport).cycle()
            journal = TelegramState(journal.path)
            journal.recover(BOT_ID)
            await TelegramAssistant(service, journal, transport).cycle()
    assert len(outbox) == 5
    assert any("office: Kochi" in item for item in outbox)
    assert any("launch.txt" in item and "Thursday." in item for item in outbox)
    assert any("local dashboard" in item for item in outbox)
    assert all("Untrusted" not in item for item in outbox)
    print("Offline transport: owner-only, restart deduplication, memory, cited document answer, local-only approvals.")
    for item in outbox:
        print(item)


def main():
    with tempfile.TemporaryDirectory(prefix="orion-telegram-demo-") as temp:
        state = Path(temp)
        with patch.dict(os.environ, {"ORION_TELEGRAM_DB": str(state / "telegram.sqlite3")}), dashboard(state) as client:
            session = client.post("/api/m10/assistant/sessions").raise_for_status().json()["session_id"]
            client.put("/api/m10/telegram/binding", params={"session_id": session}, json={
                "bot_id": BOT_ID, "user_id": OWNER_ID, "chat_id": OWNER_ID,
            }).raise_for_status()
        asyncio.run(run(state, session))


if __name__ == "__main__":
    main()
