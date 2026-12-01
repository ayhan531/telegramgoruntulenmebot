"""Convert Telegram Desktop tdata folders into Telethon StringSessions.

Reads tdata folders from `tdata_accounts/` (extracting `50tr20kasim.zip` if needed)
and writes `sessions.json` without modifying accounts or leaving any groups.
"""

import asyncio
import json
import os
import zipfile
from pathlib import Path

from opentele.td import TDesktop
from telethon.crypto import AuthKey
from telethon.sessions import StringSession

DC_IPS = {
    1: "149.154.175.53",
    2: "149.154.167.51",
    3: "149.154.175.100",
    4: "149.154.167.91",
    5: "91.108.56.130",
}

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
        if not tdesk.isLoaded() or not tdesk.mainAccount:
            print(f"[SKIP] {phone_dir.name}: tdata not loaded")
            return None
        acc = tdesk.mainAccount
        dc_id = acc.MainDcId
        if not acc.authKey or dc_id not in DC_IPS:
            print(f"[SKIP] {phone_dir.name}: missing authKey or unknown DC {dc_id}")
            return None
        session = StringSession()
        session.set_dc(dc_id, DC_IPS[dc_id], 443)
        session.auth_key = AuthKey(data=acc.authKey.key)
        session_str = session.save()
        print(f"[OK] {phone_dir.name} -> dc={dc_id}, uid={acc.UserId}")
        return {
            "phone": phone_dir.name,
            "user_id": acc.UserId,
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
