"""Telegram View Booster Bot & Control Panel for Render."""

import asyncio
import base64
import io
import json
import logging
import os
import random
import re
import uuid
from pathlib import Path

import qrcode
from aiohttp import web
from dotenv import load_dotenv
from telethon import TelegramClient
from telethon.errors import FloodWaitError, UserAlreadyParticipantError
from telethon.sessions import StringSession
from telethon.tl.functions.channels import JoinChannelRequest
from telethon.tl.functions.messages import GetMessagesViewsRequest, ImportChatInviteRequest

from panel_ui import PANEL_HTML

load_dotenv()

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger("view-bot")

API_ID = int(os.getenv("API_ID", "37347062"))
API_HASH = os.getenv("API_HASH", "9bc48bc153c6c5351cc2aa7335851695")
DEFAULT_CHAT = os.getenv("TARGET_CHATS", "-5548932047")
DEFAULT_INVITE = os.getenv("INVITE_HASH", "JjusJvTOszZhYTk0")
MIN_DELAY = float(os.getenv("MIN_DELAY", "0.5"))
MAX_DELAY = float(os.getenv("MAX_DELAY", "2.5"))
PORT = int(os.getenv("PORT", "10000"))

STATE_FILE = Path("state.json")

stats = {"messages_processed": 0, "views_incremented": 0}
clients: dict[str, dict] = {}  # phone -> {"client": TelegramClient, "user_id": int, "session": str}
watchers: dict[str, asyncio.Task] = {}  # target_str -> Task
qr_jobs: dict[str, dict] = {}
state = {"view_limit": 50, "chats": [], "accounts": []}


def save_state() -> None:
    STATE_FILE.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")


def load_initial_state() -> None:
    if STATE_FILE.exists():
        loaded = json.loads(STATE_FILE.read_text(encoding="utf-8"))
        state.update(loaded)
        return
    sess_file = Path("sessions.json")
    env_json = os.getenv("SESSIONS_JSON", "").strip()
    if env_json:
        state["accounts"] = json.loads(env_json)
    elif sess_file.exists():
        state["accounts"] = json.loads(sess_file.read_text(encoding="utf-8"))
    if DEFAULT_CHAT:
        state["chats"] = [{"target": DEFAULT_CHAT, "title": "Ana Grup", "invite": DEFAULT_INVITE}]
    save_state()


async def connect_account(entry: dict) -> bool:
    phone = entry.get("phone", "unknown")
    sess_str = entry["session"]
    client = TelegramClient(StringSession(sess_str), API_ID, API_HASH)
    try:
        await client.connect()
        if await client.is_user_authorized():
            me = await client.get_me()
            clients[phone] = {"client": client, "user_id": me.id, "session": sess_str}
            entry["user_id"] = me.id
            return True
        await client.disconnect()
    except Exception as exc:
        log.warning(f"[{phone}] Connect failed: {exc}")
    return False


async def join_target_all(target: str) -> tuple[int, str | None, str | None]:
    """Join all active clients to invite link or username. Returns (joined_count, resolved_id, title)."""
    invite_match = re.search(r"(?:t\.me/\+|joinchat/)([A-Za-z0-9_-]+)", target)
    joined = 0
    resolved_id = None
    title = None

    for phone, info in list(clients.items()):
        c: TelegramClient = info["client"]
        try:
            if invite_match:
                res = await c(ImportChatInviteRequest(invite_match.group(1)))
                if hasattr(res, "chats") and res.chats:
                    ch = res.chats[0]
                    resolved_id = str(getattr(ch, "id", ""))
                    if resolved_id and not resolved_id.startswith("-"):
                        resolved_id = f"-100{resolved_id}" if getattr(ch, "megagroup", False) or getattr(ch, "broadcast", False) else f"-{resolved_id}"
                    title = getattr(ch, "title", None)
                joined += 1
            elif target.startswith("@") or "t.me/" in target:
                uname = target.split("t.me/")[-1].strip("/")
                ent = await c.get_entity(uname)
                await c(JoinChannelRequest(ent))
                resolved_id = str(ent.id)
                title = getattr(ent, "title", uname)
                joined += 1
            await asyncio.sleep(random.uniform(0.8, 1.8))
        except UserAlreadyParticipantError:
            joined += 1
        except FloodWaitError as fw:
            await asyncio.sleep(fw.seconds + 1)
        except Exception as exc:
            log.debug(f"[{phone}] join err: {exc}")
    return joined, resolved_id, title


async def boost_view(client: TelegramClient, phone: str, chat_id: int | str, msg_id: int) -> None:
    await asyncio.sleep(random.uniform(MIN_DELAY, MAX_DELAY))
    try:
        ent = await client.get_input_entity(int(chat_id) if str(chat_id).lstrip("-").isdigit() else chat_id)
        await client(GetMessagesViewsRequest(peer=ent, id=[msg_id], increment=True))
        try:
            await client.send_read_acknowledge(ent, max_id=msg_id)
        except Exception:
            pass
        stats["views_incremented"] += 1
    except FloodWaitError as fw:
        await asyncio.sleep(fw.seconds + 1)
    except Exception as exc:
        log.debug(f"[{phone}] view err: {exc}")


async def boost_message_across_accounts(chat_id: int | str, msg_id: int) -> None:
    limit = max(1, int(state.get("view_limit", 50)))
    selected = list(clients.items())[:limit]
    stats["messages_processed"] += 1
    tasks = [boost_view(info["client"], phone, chat_id, msg_id) for phone, info in selected]
    await asyncio.gather(*tasks, return_exceptions=True)


async def poll_chat(chat_entry: dict) -> None:
    target = chat_entry["target"]
    chat_key = int(target) if str(target).lstrip("-").isdigit() else target
    watcher_client = None
    entity = None

    for phone, info in list(clients.items()):
        c: TelegramClient = info["client"]
        try:
            await c.get_dialogs(limit=50)
            entity = await c.get_entity(chat_key)
            watcher_client = c
            if not chat_entry.get("title"):
                chat_entry["title"] = getattr(entity, "title", str(target))
                save_state()
            log.info(f"Watching {target} using [{phone}]")
            break
        except Exception:
            continue

    if not watcher_client or not entity:
        log.warning(f"No account has access to {target} yet.")
        return

    seen_ids: set[int] = set()
    try:
        for m in await watcher_client.get_messages(entity, limit=5):
            seen_ids.add(m.id)
    except Exception:
        pass

    while True:
        await asyncio.sleep(4)
        try:
            msgs = await watcher_client.get_messages(entity, limit=5)
            for m in reversed(msgs):
                if m.id not in seen_ids:
                    seen_ids.add(m.id)
                    asyncio.create_task(boost_message_across_accounts(chat_key, m.id))
        except asyncio.CancelledError:
            break
        except Exception as exc:
            log.warning(f"Poll err {target}: {exc}")


def start_watcher(chat_entry: dict) -> None:
    t = str(chat_entry["target"])
    if t in watchers and not watchers[t].done():
        return
    watchers[t] = asyncio.create_task(poll_chat(chat_entry))


# --- HTTP Panel & API ---
async def handle_index(_req: web.Request) -> web.Response:
    return web.Response(text=PANEL_HTML, content_type="text/html")


async def handle_health(_req: web.Request) -> web.Response:
    return web.json_response({"status": "ok", "active_accounts": len(clients), **stats})


async def handle_status(_req: web.Request) -> web.Response:
    return web.json_response({
        "active_accounts": len(clients),
        "view_limit": state.get("view_limit", 50),
        "chats": state.get("chats", []),
        "accounts": [{"phone": p, "user_id": i["user_id"]} for p, i in clients.items()],
        **stats,
    })


async def handle_limit(req: web.Request) -> web.Response:
    data = await req.json()
    state["view_limit"] = max(1, int(data.get("view_limit", 50)))
    save_state()
    return web.json_response({"ok": True, "message": f"Limit {state['view_limit']} olarak kaydedildi."})


async def handle_add_chat(req: web.Request) -> web.Response:
    data = await req.json()
    raw = str(data.get("target", "")).strip()
    if not raw:
        return web.json_response({"ok": False, "message": "Geçersiz hedef."}, status=400)
    joined, resolved_id, title = await join_target_all(raw)
    target_id = resolved_id or raw
    entry = {"target": target_id, "title": title or target_id, "raw": raw}
    if not any(c["target"] == target_id for c in state["chats"]):
        state["chats"].append(entry)
        save_state()
    start_watcher(entry)
    return web.json_response({"ok": True, "message": f"{joined} hesap katıldı ve izleme başlatıldı ({target_id})."})


async def handle_del_chat(req: web.Request) -> web.Response:
    data = await req.json()
    target = str(data.get("target", ""))
    state["chats"] = [c for c in state["chats"] if c["target"] != target]
    save_state()
    if target in watchers:
        watchers[target].cancel()
        del watchers[target]
    return web.json_response({"ok": True})


async def handle_boost(req: web.Request) -> web.Response:
    data = await req.json()
    target = str(data.get("target", ""))
    chat_key = int(target) if target.lstrip("-").isdigit() else target
    for _p, info in clients.items():
        try:
            msgs = await info["client"].get_messages(chat_key, limit=5)
            for m in msgs:
                asyncio.create_task(boost_message_across_accounts(chat_key, m.id))
            return web.json_response({"ok": True, "message": f"Son {len(msgs)} mesaj için görüntülenme başlatıldı."})
        except Exception:
            continue
    return web.json_response({"ok": False, "message": "Hiçbir hesap bu gruba erişemedi."})


async def handle_add_account(req: web.Request) -> web.Response:
    data = await req.json()
    phone = str(data.get("phone", "custom")).strip()
    sess = str(data.get("session", "")).strip()
    entry = {"phone": phone, "session": sess}
    if await connect_account(entry):
        state["accounts"].append(entry)
        save_state()
        return web.json_response({"ok": True, "message": f"{phone} eklendi."})
    return web.json_response({"ok": False, "message": "Session geçersiz veya bağlanamadı."})


async def handle_del_account(req: web.Request) -> web.Response:
    data = await req.json()
    phone = str(data.get("phone", ""))
    if phone in clients:
        await clients[phone]["client"].disconnect()
        del clients[phone]
    state["accounts"] = [a for a in state["accounts"] if a.get("phone") != phone]
    save_state()
    return web.json_response({"ok": True})


async def handle_qr_start(_req: web.Request) -> web.Response:
    qr_id = str(uuid.uuid4())
    client = TelegramClient(StringSession(), API_ID, API_HASH)
    await client.connect()
    qr_login = await client.qr_login()

    img = qrcode.make(qr_login.url)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    b64 = base64.b64encode(buf.getvalue()).decode()
    qr_jobs[qr_id] = {"status": "waiting"}

    async def wait_qr() -> None:
        try:
            await qr_login.wait(timeout=120)
            me = await client.get_me()
            phone = f"+{me.phone}" if me.phone else f"id_{me.id}"
            sess_str = client.session.save()
            clients[phone] = {"client": client, "user_id": me.id, "session": sess_str}
            state["accounts"].append({"phone": phone, "user_id": me.id, "session": sess_str})
            save_state()
            qr_jobs[qr_id] = {"status": "ok", "phone": phone}
        except Exception as exc:
            qr_jobs[qr_id] = {"status": "error", "error": str(exc)}
            await client.disconnect()

    asyncio.create_task(wait_qr())
    return web.json_response({"qr_id": qr_id, "qr_data_url": f"data:image/png;base64,{b64}"})


async def handle_qr_status(req: web.Request) -> web.Response:
    qr_id = req.query.get("qr_id", "")
    return web.json_response(qr_jobs.get(qr_id, {"status": "error", "error": "Bulunamadı"}))


async def main() -> None:
    load_initial_state()
    await asyncio.gather(*(connect_account(a) for a in state["accounts"]))
    log.info(f"Connected {len(clients)}/{len(state['accounts'])} accounts.")

    app = web.Application()
    app.router.add_get("/", handle_index)
    app.router.add_get("/health", handle_health)
    app.router.add_get("/api/status", handle_status)
    app.router.add_post("/api/limit", handle_limit)
    app.router.add_post("/api/chats", handle_add_chat)
    app.router.add_delete("/api/chats", handle_del_chat)
    app.router.add_post("/api/boost", handle_boost)
    app.router.add_post("/api/accounts", handle_add_account)
    app.router.add_delete("/api/accounts", handle_del_account)
    app.router.add_post("/api/qr/start", handle_qr_start)
    app.router.add_get("/api/qr/status", handle_qr_status)

    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "0.0.0.0", PORT).start()
    log.info(f"Panel listening on 0.0.0.0:{PORT}")

    for c in state["chats"]:
        start_watcher(c)

    await asyncio.Event().wait()


if __name__ == "__main__":
    asyncio.run(main())
