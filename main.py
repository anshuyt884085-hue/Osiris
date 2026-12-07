#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# language: Python 3.10+, file: infobot.py, deps: pyTelegramBotAPI requests
# pip install pyTelegramBotAPI requests

import os
import time
import threading
import requests
from datetime import datetime
from http.server import BaseHTTPRequestHandler, HTTPServer
from telebot import TeleBot, types

# ============================================================
# CONFIG
# ============================================================
BOT_TOKEN = "9246329800:AAF68gzUYDY_3Hsr1hwPVK-SPBuk6zRzydU"
OWNER_ID  = 8785590284

ALTAF_BASE    = "https://altaf-api-maker.base44.app/functions/lookup"
ALTAF_KEY     = "Demo"
ALTAF_TIMEOUT = 25

AUTODELETE_SECONDS = 10 * 60
HEARTBEAT_INTERVAL = 10 * 60

# self-ping URL — Render pe deploy karne ke baad apna URL daal
# example: "https://mybot.onrender.com"
SELF_PING_URL = "https://osiris-euww.onrender.com/health"   # <-- baad mein daal dena

# Official group
OFFICIAL_GROUP_LINK     = "https://t.me/osirisxflert"
OFFICIAL_GROUP_USERNAME = "osirisxflert"
OFFICIAL_GROUP_ID       = None   # private group ho toh -100... daal

HEALTH_PORT = 10000

bot = TeleBot(BOT_TOKEN)

# ============================================================
# HEARTBEAT STATE
# ============================================================
_hb_lock        = threading.Lock()
_hb_last_msg_id = None
_hb_start_time  = time.time()
_hb_count       = 0

# ============================================================
# AUTODELETE
# ============================================================
def _schedule_delete(chat_id, message_id, delay=AUTODELETE_SECONDS):
    def _worker():
        time.sleep(delay)
        try:
            bot.delete_message(chat_id, message_id)
        except Exception:
            pass
    threading.Thread(target=_worker, daemon=True).start()

def reply_autodelete(message, text, parse_mode="Markdown"):
    try:
        msg = bot.reply_to(message, text, parse_mode=parse_mode)
        _schedule_delete(msg.chat.id, msg.message_id)
        return msg
    except Exception as e:
        print(f"reply fail: {e}")

# ============================================================
# SELF-PING + HEARTBEAT
# ============================================================
def _self_ping():
    if not SELF_PING_URL:
        return False, "not configured", 0
    t0 = time.time()
    try:
        r = requests.get(f"{SELF_PING_URL.rstrip('/')}/health", timeout=15)
        ms = int((time.time() - t0) * 1000)
        return r.status_code == 200, f"HTTP {r.status_code}", ms
    except Exception as e:
        return False, str(e)[:60], int((time.time() - t0) * 1000)

def _build_heartbeat_text(ping_ok, ping_detail, ping_ms):
    global _hb_count
    uptime = int(time.time() - _hb_start_time)
    h, m, s = uptime // 3600, (uptime % 3600) // 60, uptime % 60
    now = datetime.now().strftime("%d-%b-%Y %I:%M:%S %p")
    icon = "🟢" if ping_ok else "🔴"
    ping_line = (f"{icon} *Self-ping* : `{ping_detail}` ({ping_ms}ms)"
                 if SELF_PING_URL else "⚪ *Self-ping* : not configured")
    return "\n".join([
        "💓 *BOT HEARTBEAT*",
        f"`{'━' * 24}`",
        "",
        f"🕒 *Time*    : `{now}`",
        f"⏱ *Uptime*  : `{h}h {m}m {s}s`",
        f"🔁 *Beat #*  : `{_hb_count}`",
        f"📡 *Interval*: every 10 min",
        "",
        ping_line,
        "",
        "✅ Bot is alive and running.",
        f"`{'━' * 24}`",
        "_Har 10 min mein refresh hota hai._",
    ])

def _heartbeat_loop():
    global _hb_last_msg_id, _hb_count
    time.sleep(5)
    while True:
        try:
            ok, detail, ms = _self_ping()
            _hb_count += 1
            text = _build_heartbeat_text(ok, detail, ms)
            with _hb_lock:
                if _hb_last_msg_id is not None:
                    try:
                        bot.delete_message(OWNER_ID, _hb_last_msg_id)
                    except Exception:
                        pass
                try:
                    msg = bot.send_message(OWNER_ID, text, parse_mode="Markdown")
                    _hb_last_msg_id = msg.message_id
                except Exception as e:
                    print(f"heartbeat send fail: {e}")
                    _hb_last_msg_id = None
        except Exception as e:
            print(f"heartbeat loop err: {e}")
        time.sleep(HEARTBEAT_INTERVAL)

# ============================================================
# HEALTH SERVER
# ============================================================
def _run_health_server():
    port = int(os.environ.get("PORT", HEALTH_PORT))

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path == "/health":
                body = b'{"status":"ok"}'
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            else:
                self.send_response(404)
                self.end_headers()
        def log_message(self, format, *args):
            pass

    try:
        server = HTTPServer(("0.0.0.0", port), Handler)
        print(f"🌐 health server :{port}")
        server.serve_forever()
    except Exception as e:
        print(f"health server err: {e}")

# ============================================================
# GROUP GUARD
# ============================================================
def _is_official_group(chat):
    if chat is None:
        return False
    if getattr(chat, "type", "") not in ("group", "supergroup"):
        return False
    if OFFICIAL_GROUP_ID is not None:
        return chat.id == OFFICIAL_GROUP_ID
    uname = (getattr(chat, "username", "") or "").lower()
    return uname == OFFICIAL_GROUP_USERNAME.lower()

def _dm_block_reply(message):
    text = (
        "🔒 *ACCESS RESTRICTED*\n"
        "━━━━━━━━━━━━━━━━━━━━━━\n"
        "❌ Ye bot sirf *official group* mein kaam karta hai.\n\n"
        f"👥 *Join:* {OFFICIAL_GROUP_LINK}\n\n"
        "📌 Group mein command bhejo:\n"
        "• `/num <number>` ya `/number <number>`\n"
        "• `/tgid <id or @user>`\n"
        "• `/userid <id or @user>`"
    )
    try:
        msg = bot.send_message(message.chat.id, text, parse_mode="Markdown")
        _schedule_delete(message.chat.id, msg.message_id)
    except Exception as e:
        print(f"dm_block fail: {e}")

def guard(func):
    def wrapper(message, *args, **kwargs):
        if not _is_official_group(getattr(message, "chat", None)):
            _dm_block_reply(message)
            return
        return func(message, *args, **kwargs)
    return wrapper

# ============================================================
# API
# ============================================================
def fetch_records(tool, query):
    try:
        r = requests.get(
            ALTAF_BASE,
            params={"tool": tool, "key": ALTAF_KEY, "q": query},
            timeout=ALTAF_TIMEOUT,
        )
    except Exception as e:
        return [], f"request fail: {e}"
    if r.status_code != 200:
        return [], f"HTTP {r.status_code}"
    try:
        data = r.json()
    except Exception:
        return [], "invalid JSON"
    if not data.get("success"):
        return [], data.get("error") or data.get("message") or "API failure"

    result = data.get("result") or {}
    records = result.get("records")
    if isinstance(records, list) and records:
        return [x for x in records if isinstance(x, dict)], None
    fields = result.get("fields")
    if isinstance(fields, dict) and fields:
        return [fields], None
    return [], None

# ============================================================
# RENDER
# ============================================================
def _emoji(k):
    return {
        "owner_name":"👤","father_name":"👨","mobile_no":"📱","alt_mobile":"📞",
        "aadhar_card_no":"🆔","circle":"📡","address":"🏠","email":"📧","dob":"🎂",
        "gender":"⚧","operator":"📶","state":"🗺️","district":"🏙️","pincode":"📮",
        "telegram_id":"🆔","phone_number":"📱","country":"🌍","verification":"✅",
        "data_source":"🗄️","generated":"🕒",
    }.get(k, "🔹")

def _label(k):
    return {
        "owner_name":"Name","father_name":"Father","mobile_no":"Mobile",
        "alt_mobile":"Alt Mobile","aadhar_card_no":"Aadhaar","circle":"Circle",
        "address":"Address","email":"Email","dob":"DOB","gender":"Gender",
        "operator":"Operator","state":"State","district":"District","pincode":"Pincode",
        "telegram_id":"TG ID","phone_number":"Phone","country":"Country",
        "verification":"Verified","data_source":"Source","generated":"Generated",
    }.get(k, k.replace("_", " ").title())

def _val(v):
    if v is None:
        return '"N/A"'
    s = str(v).replace("\n", " ").strip()
    return f'"{s}"' if s else '"N/A"'

def build_card(query, records, icon, title):
    seen, unique = set(), []
    for rec in records:
        key = tuple((k, str(v)) for k, v in sorted(rec.items()))
        if key not in seen:
            seen.add(key)
            unique.append(rec)
    total, n_uniq = len(records), len(unique)
    lines = [
        f"{icon} *{title}*",
        f"`{'━' * 24}`",
        "",
        f"🔎 *Query*   : {_val(query)}",
        f"📦 *Records* : {_val(total)}" +
            (f"  (unique: {_val(n_uniq)})" if total != n_uniq else ""),
        f"`{'━' * 24}`",
    ]
    for idx, rec in enumerate(unique, 1):
        lines += ["", f"*▸ RECORD #{idx}*", f"`{'─' * 22}`"]
        for k, v in rec.items():
            if v is None or str(v).strip() == "":
                continue
            lines.append(f"{_emoji(k)} `{_label(k):<11}`: {_val(v)}")
        lines.append(f"`{'─' * 22}`")
    return "\n".join(lines)

# ============================================================
# COMMANDS
# ============================================================
@bot.message_handler(commands=["start"])
@guard
def cmd_start(message):
    reply_autodelete(message,
        "👋 *Info Bot*\n"
        "━━━━━━━━━━━━━━━━━━━━━━\n"
        "📞 `/num <number>` ya `/number <number>`\n"
        "🆔 `/tgid <id or @user>`\n"
        "🆔 `/userid <id or @user>` (reply bhi chalega)\n\n"
        "📌 *Examples:*\n"
        "`/num 7390902807`\n"
        "`/number 7390902807`\n"
        "`/tgid 7387360867`\n"
        "`/userid 7387360867`\n\n"
        "⏱️ _Sab messages 10 min baad auto-delete._"
    )

@bot.message_handler(commands=["num", "number"])
@guard
def cmd_num(message):
    parts = message.text.split(maxsplit=1)
    if len(parts) < 2:
        reply_autodelete(message, "📞 *Usage:* `/num 9876543210` ya `/number 9876543210`")
        return
    q = parts[1].strip()
    bot.send_chat_action(message.chat.id, "typing")
    records, err = fetch_records("num", q)
    if err:
        reply_autodelete(message, f"❌ *FAILED*\n\n{_val(err)}")
        return
    if not records:
        reply_autodelete(message, f"📞 *NUMBER INFO*\n\n⚠️ Koi record nahi mila {_val(q)}.")
        return
    reply_autodelete(message, build_card(q, records, "📞", "NUMBER INFO CARD"))

@bot.message_handler(commands=["tgid", "userid"])
@guard
def cmd_tgid(message):
    if message.reply_to_message and message.reply_to_message.from_user:
        u = message.reply_to_message.from_user
        q = str(u.id)
        bot.send_chat_action(message.chat.id, "typing")
        records, err = fetch_records("tgnum", q)
        label = f"@{u.username}" if u.username else q
        if err:
            reply_autodelete(message, f"❌ *FAILED*\n\n{_val(err)}")
            return
        if not records:
            reply_autodelete(message, f"🆔 *TG → NUMBER*\n\n⚠️ Koi record nahi mila {_val(label)}.")
            return
        reply_autodelete(message, build_card(label, records, "🆔", "TG → NUMBER CARD"))
        return

    parts = message.text.split(maxsplit=1)
    if len(parts) < 2:
        reply_autodelete(message,
            "🆔 *Usage:*\n"
            "• `/tgid 7387360867`\n"
            "• `/userid 7387360867`\n"
            "• `/tgid @username`\n"
            "• reply + `/userid`")
        return
    q = parts[1].strip()
    bot.send_chat_action(message.chat.id, "typing")
    records, err = fetch_records("tgnum", q)
    if err:
        reply_autodelete(message, f"❌ *FAILED*\n\n{_val(err)}")
        return
    if not records:
        reply_autodelete(message, f"🆔 *TG → NUMBER*\n\n⚠️ Koi record nahi mila {_val(q)}.")
        return
    reply_autodelete(message, build_card(q, records, "🆔", "TG → NUMBER CARD"))

@bot.message_handler(func=lambda m: True, content_types=["text"])
def catch_all(message):
    if not _is_official_group(getattr(message, "chat", None)):
        _dm_block_reply(message)

# ============================================================
# MAIN
# ============================================================
if __name__ == "__main__":
    print("🤖 Info Bot starting...")
    print(f"👤 Owner: {OWNER_ID}")
    print(f"📡 Self-ping: {SELF_PING_URL or '(not set)'}")
    print(f"💓 Heartbeat: every {HEARTBEAT_INTERVAL // 60} min")

    threading.Thread(target=_run_health_server, daemon=True).start()
    threading.Thread(target=_heartbeat_loop, daemon=True).start()

    bot.infinity_polling(timeout=10, long_polling_timeout=5)
