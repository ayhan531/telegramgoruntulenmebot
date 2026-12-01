"""Telegram View Booster Bot for Render.

Connects multiple Telethon StringSessions (converted from tdata),
listens for new messages in configured target channels/groups, and
increments message views without modifying accounts or leaving any groups.
"""

import asyncio
import json
import logging
import os
import random
from pathlib import Path

from aiohttp import web
from dotenv import load_dotenv
from telethon import TelegramClient, events
from telethon.errors import FloodWaitError, UserAlreadyParticipantError
from telethon.sessions import StringSession
from telethon.tl.functions.messages import GetMessagesViewsRequest, ImportChatInviteRequest

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
log = logging.getLogger("view-bot")

API_ID = int(os.getenv("API_ID", "37347062"))
API_HASH = os.getenv("API_HASH", "9bc48bc153c6c5351cc2aa7335851695")
TARGET_CHATS_RAW = os.getenv("TARGET_CHATS", "-5548932047")
INVITE_HASH = os.getenv("INVITE_HASH", "JjusJvTOszZhYTk0")
MIN_DELAY = float(os.getenv("MIN_DELAY", "0.5"))
MAX_DELAY = float(os.getenv("MAX_DELAY", "3.0"))
PORT = int(os.getenv("PORT", "10000"))

stats = {
    "active_accounts": 0,
    "monitored_chats": [],
    "messages_processed": 0,
    "views_incremented": 0,
}


def parse_target_chats(raw: str) -> list[int | str]:
    chats: list[int | str] = []
    for item in raw.split(","):
        item = item.strip()
        if not item:
            continue
        if item.lstrip("-").isdigit():
            chats.append(int(item))
        else:
            chats.append(item)
    return chats


def load_sessions() -> list[dict]:
    env_json = os.getenv("SESSIONS_JSON", "").strip()
    if env_json:
        return json.loads(env_json)
    local_file = Path("sessions.json")
    if local_file.exists():
        return json.loads(local_file.read_text(encoding="utf-8"))
    raise RuntimeError("No SESSIONS_JSON env var or sessions.json file found.")


async def boost_view_for_client(
    client: TelegramClient,
    phone: str,
    chat_id: int,
    msg_id: int,
) -> None:
    delay = random.uniform(MIN_DELAY, MAX_DELAY)
    await asyncio.sleep(delay)
    try:
        entity = await client.get_input_entity(chat_id)
        await client(GetMessagesViewsRequest(peer=entity, id=[msg_id], increment=True))
        try:
            await client.send_read_acknowledge(entity, max_id=msg_id)
        except Exception:
            pass
        stats["views_incremented"] += 1
    except FloodWaitError as fw:
        log.warning(f"[{phone}] FloodWait {fw.seconds}s")
        await asyncio.sleep(fw.seconds + 1)
    except Exception as exc:
        log.debug(f"[{phone}] view failed for chat={chat_id} msg={msg_id}: {exc}")


async def start_http_server() -> web.AppRunner:
    app = web.Application()

    async def handle_health(_request: web.Request) -> web.Response:
        return web.json_response({"status": "ok", **stats})

    app.router.add_get("/", handle_health)
    app.router.add_get("/health", handle_health)

    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", PORT)
    await site.start()
    log.info(f"HTTP health server listening on 0.0.0.0:{PORT}")
    return runner


async def main() -> None:
    if not API_ID or not API_HASH:
        raise RuntimeError("API_ID and API_HASH must be set.")

    sessions = load_sessions()
    target_chats = parse_target_chats(TARGET_CHATS_RAW)
    stats["monitored_chats"] = [str(c) for c in target_chats]

    clients: list[tuple[str, TelegramClient]] = []
    for entry in sessions:
        phone = entry.get("phone", "unknown")
        sess_str = entry["session"]
        client = TelegramClient(StringSession(sess_str), API_ID, API_HASH)
        try:
            await client.connect()
            if await client.is_user_authorized():
                clients.append((phone, client))
            else:
                log.warning(f"[{phone}] Session unauthorized, skipping.")
                await client.disconnect()
        except Exception as exc:
            log.warning(f"[{phone}] Failed to connect: {exc}")

    stats["active_accounts"] = len(clients)
    log.info(f"Connected {len(clients)}/{len(sessions)} accounts.")

    await start_http_server()

    if INVITE_HASH and clients:
        log.info(f"Ensuring {len(clients)} accounts are joined via invite hash...")
        for phone, c in clients:
            try:
                await c(ImportChatInviteRequest(INVITE_HASH))
                log.info(f"[{phone}] Joined target chat")
                await asyncio.sleep(random.uniform(1.0, 2.5))
            except UserAlreadyParticipantError:
                pass
            except FloodWaitError as fw:
                log.warning(f"[{phone}] Join FloodWait {fw.seconds}s")
                await asyncio.sleep(fw.seconds + 1)
            except Exception as exc:
                log.warning(f"[{phone}] Join error: {exc}")

    if not clients:
        log.error("No active clients available. Keeping HTTP server alive.")
        await asyncio.Event().wait()
        return

    if not target_chats:
        log.warning("TARGET_CHATS is empty. Set TARGET_CHATS to monitor channels/groups.")
        await asyncio.Event().wait()
        return

    # Find a client that has access to the target chat(s) and poll for new messages
    async def poll_chat(chat_id: int | str) -> None:
        watcher = None
        entity = None
        for phone, c in clients:
            try:
                await c.get_dialogs(limit=50)
                entity = await c.get_entity(chat_id)
                watcher = (phone, c)
                log.info(f"Watching {chat_id} using [{phone}]")
                break
            except Exception:
                continue

        if not watcher or not entity:
            log.error(f"No connected account has access to {chat_id}!")
            return

        _phone, w_client = watcher
        seen_ids: set[int] = set()
        try:
            initial = await w_client.get_messages(entity, limit=5)
            for m in initial:
                seen_ids.add(m.id)
        except Exception as exc:
            log.warning(f"Initial fetch failed for {chat_id}: {exc}")

        while True:
            await asyncio.sleep(4)
            try:
                msgs = await w_client.get_messages(entity, limit=5)
                for m in reversed(msgs):
                    if m.id not in seen_ids:
                        seen_ids.add(m.id)
                        stats["messages_processed"] += 1
                        log.info(f"New message chat={chat_id} msg_id={m.id} -> boosting across {len(clients)} accounts")
                        tasks = [
                            boost_view_for_client(c, phone, chat_id, m.id)
                            for phone, c in clients
                        ]
                        asyncio.create_task(asyncio.gather(*tasks, return_exceptions=True))
            except Exception as exc:
                log.warning(f"Poll error for {chat_id}: {exc}")

    await asyncio.gather(*(poll_chat(c) for c in target_chats))


if __name__ == "__main__":
    asyncio.run(main())
