"""Convert Telegram Desktop tdata folders into Telethon StringSessions.

Reads tdata folders from `tdata_accounts/` (extracting `50tr20kasim.zip` if needed)
and writes `sessions.json` without modifying accounts or leaving any groups.
"""

import asyncio
import json
import os
import zipfile
from pathlib import Path

from opentele.api import UseCurrentSession
from opentele.td import TDesktop
from telethon.sessions import StringSession

ZIP_PATH = Path("50tr20kasim.zip")
TDATA_ROOT = Path("tdata_accounts")
OUTPUT_FILE = Path("sessions.json")


def extract_zip_if_needed() -> None:
    if TDATA_ROOT.exists() and any(TDATA_ROOT.iterdir()):
        return
    if not ZIP_PATH.exists():
        raise FileNotFoundError(f"{ZIP_PATH} not found and {TDATA_ROOT} is empty.")
    print(f"Extracting {ZIP_PATH} -> {TDATA_ROOT} ...")
    TDATA_ROOT.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(ZIP_PATH, "r") as zf:
        zf.extractall(TDATA_ROOT)


async def convert_one(phone_dir: Path) -> dict | None:
    tdata_path = phone_dir / "tdata"
    if not tdata_path.exists():
        return None
    try:
        tdesk = TDesktop(str(tdata_path))
        if not tdesk.isLoaded():
            print(f"[SKIP] {phone_dir.name}: tdata not loaded")
            return None
        client = await tdesk.ToTelethon(session=StringSession(), flag=UseCurrentSession)
        await client.connect()
        if not await client.is_user_authorized():
            print(f"[SKIP] {phone_dir.name}: not authorized")
            await client.disconnect()
            return None
        me = await client.get_me()
        session_str = client.session.save()
        await client.disconnect()
        print(f"[OK] {phone_dir.name} -> id={me.id}")
        return {
            "phone": phone_dir.name,
            "user_id": me.id,
            "session": session_str,
        }
    except Exception as exc:
        print(f"[ERR] {phone_dir.name}: {exc}")
        return None


async def main() -> None:
    extract_zip_if_needed()
    accounts = []
    for entry in sorted(TDATA_ROOT.iterdir()):
        if entry.is_dir():
            res = await convert_one(entry)
            if res:
                accounts.append(res)

    OUTPUT_FILE.write_text(json.dumps(accounts, indent=2), encoding="utf-8")
    print(f"\nDone! Converted {len(accounts)} accounts -> {OUTPUT_FILE}")
    print("You can copy the contents of sessions.json into Render's SESSIONS_JSON env var.")


if __name__ == "__main__":
    asyncio.run(main())
