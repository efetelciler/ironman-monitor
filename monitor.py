#!/usr/bin/env python3
"""IRONMAN registration monitor.

Checks each race page in races.json, works out a registration status, and
sends a Telegram and/or WhatsApp message when that status changes
(e.g. COMING_SOON -> OPEN). State is kept in state.json between runs.

Environment variables (set as GitHub Actions secrets):
  TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID      -> Telegram (recommended)
  CALLMEBOT_PHONE, CALLMEBOT_APIKEY         -> WhatsApp via CallMeBot (optional)
  HEARTBEAT=1                               -> also send a daily "still alive" summary
"""
import hashlib
import json
import os
import re
import sys
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path

import requests
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parent
RACES_FILE = ROOT / "races.json"
STATE_FILE = ROOT / "state.json"

HEADERS = {
    "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                   "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"),
    "Accept-Language": "en-US,en;q=0.9",
}

# Order matters: first match wins.
PATTERNS = [
    ("SOLD_OUT", r"\bsold\s*out\b|\bwait\s*list\b|\bwaitlist\b|vyprodáno|wyprzedane"),
    ("OPEN", r"registration\s+(is\s+)?(now\s+)?open|register\s+now|sign\s+up\s+now|"
             r"enter\s+now|book\s+(your\s+)?(slot|place)|zapisy\s+otwarte|registrace\s+(je\s+)?otev"),
    ("COMING_SOON", r"coming\s+soon|registration\s+opens|opens\s+on|notify\s+me|"
                    r"get\s+notified|sign\s+up\s+for\s+updates|pre-?registration"),
]
SNIPPET_RE = re.compile(r"[^.\n]{0,80}(regist|sold\s*out|wait\s*list|sign\s*up|slot|2027)[^.\n]{0,80}",
                        re.IGNORECASE)


def load_json(path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def page_text(html):
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "noscript", "svg"]):
        tag.decompose()
    # Keep button/link text, which is where "Register" usually lives.
    return re.sub(r"[ \t]+", " ", soup.get_text("\n")).strip()


def classify(text, must_contain=None):
    if must_contain:
        # Only look at the part of the page near the keyword (listing pages).
        idx = [m.start() for m in re.finditer(re.escape(must_contain), text, re.IGNORECASE)]
        if not idx:
            return "NOT_LISTED", "", ""
        text = "\n".join(text[max(0, i - 400): i + 400] for i in idx)
    status, evidence = "UNKNOWN", ""
    for st, pat in PATTERNS:
        m = re.search(pat, text, re.IGNORECASE)
        if m:
            ctx = text[max(0, m.start() - 40): m.end() + 40]
            status, evidence = st, re.sub(r"\s+", " ", ctx).strip()
            break
    snippets = sorted({m.group(0).strip() for m in SNIPPET_RE.finditer(text)})[:12]
    return status, "\n".join(snippets), evidence


def check(race):
    r = requests.get(race["url"], headers=HEADERS, timeout=30)
    if r.status_code >= 400:
        return {"status": f"HTTP_{r.status_code}", "fingerprint": "", "snippet": ""}
    status, snippet, evidence = classify(page_text(r.text), race.get("must_contain"))
    fp = hashlib.sha256(snippet.encode()).hexdigest()[:16]
    print(f"  evidence: {evidence!r}\n  registration text on page:\n    "
          + snippet.replace("\n", "\n    "))
    return {"status": status, "fingerprint": fp, "snippet": snippet[:600], "evidence": evidence}


def notify(message):
    sent = False
    token, chat = os.getenv("TELEGRAM_BOT_TOKEN"), os.getenv("TELEGRAM_CHAT_ID")
    if token and chat:
        resp = requests.post(f"https://api.telegram.org/bot{token}/sendMessage",
                             data={"chat_id": chat, "text": message,
                                   "disable_web_page_preview": "true"}, timeout=30)
        print("Telegram:", resp.status_code)
        sent = sent or resp.ok
    phone, key = os.getenv("CALLMEBOT_PHONE"), os.getenv("CALLMEBOT_APIKEY")
    if phone and key:
        url = ("https://api.callmebot.com/whatsapp.php?phone=" + urllib.parse.quote(phone)
               + "&text=" + urllib.parse.quote(message) + "&apikey=" + urllib.parse.quote(key))
        resp = requests.get(url, timeout=30)
        print("WhatsApp:", resp.status_code)
        sent = sent or resp.ok
    if not sent:
        print("NOTIFY (no channel configured or send failed):\n" + message)


def main():
    races = load_json(RACES_FILE, [])
    state = load_json(STATE_FILE, {})
    now = datetime.now(timezone.utc)
    first_run = not state.get("races")
    state.setdefault("races", {})
    alerts, summary = [], []

    for race in races:
        name, prev = race["name"], state["races"].get(race["name"], {})
        try:
            res = check(race)
        except requests.RequestException as e:
            res = {"status": "ERROR", "fingerprint": "", "snippet": str(e)[:200]}

        errors = prev.get("errors", 0) + 1 if res["status"].startswith(("ERROR", "HTTP_")) else 0
        res["errors"] = errors
        summary.append(f"- {name}: {res['status']}"
                       + (f'\n   matched: "{res["evidence"]}"' if res.get("evidence") else ""))
        print(name, "->", res["status"])

        if errors:
            # Keep last good status; alert once after ~6 hours of failures.
            res = {**prev, "errors": errors}
            if errors == 6:
                alerts.append(f"⚠️ {name}: page unreachable for 6 checks in a row "
                              f"({race['url']}). The URL may have changed.")
        elif not first_run and prev:
            if res["status"] != prev.get("status"):
                icon = "🚨 REGISTRATION OPEN" if res["status"] == "OPEN" else "ℹ️ Status changed"
                alerts.append(f"{icon}: {name}\n{prev.get('status')} → {res['status']}\n{race['url']}"
                              + (f"\n\n{res['snippet'][:300]}" if res["snippet"] else ""))
            elif res["fingerprint"] != prev.get("fingerprint"):
                alerts.append(f"ℹ️ Registration text changed: {name} (status {res['status']})\n"
                              f"{race['url']}\n\n{res['snippet'][:300]}")
        state["races"][name] = res

    if first_run:
        alerts.append("✅ IRONMAN monitor is running. Current status:\n" + "\n".join(summary))

    today = now.strftime("%Y-%m-%d")
    if os.getenv("HEARTBEAT") == "1" and state.get("last_heartbeat") != today and now.hour >= 4:
        alerts.append("💓 Daily check-in, monitor alive:\n" + "\n".join(summary))
        state["last_heartbeat"] = today
    state["last_heartbeat_day"] = today  # daily commit keeps the scheduled workflow active

    for a in alerts:
        notify(a)
    STATE_FILE.write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
