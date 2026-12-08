import os, time, sqlite3, random, requests, urllib.parse, threading
from http.server import BaseHTTPRequestHandler, HTTPServer

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "").strip()
OPENAI_BASE = os.getenv("OPENAI_BASE", "https://api.openai.com/v1").strip()
PAY_WALLET = os.getenv("PAY_WALLET", "THVZj6vWz663ddffFX3RUUJKQuSJ6LD9Zb").strip()
PRICE = "9.9 USDT"
try:
    ADMIN_ID = int(os.getenv("ADMIN_ID", "0").strip() or "0")
except:
    ADMIN_ID = 0

if not BOT_TOKEN:
    print("ERROR: Set BOT_TOKEN env. Get it from @BotFather on Telegram.")

API = f"https://api.telegram.org/bot{BOT_TOKEN}/" if BOT_TOKEN else ""

DB = os.path.join(os.path.dirname(__file__), "users.db")
con = sqlite3.connect(DB, check_same_thread=False)
con.execute("""CREATE TABLE IF NOT EXISTS users(
user_id INTEGER PRIMARY KEY, dream_free INT DEFAULT 1,
chat_free INT DEFAULT 1, old_free INT DEFAULT 1, paid INT DEFAULT 0)""")
con.commit()

states = {}

WELCOME = """Welcome to MINDLEAK 👁️
I read what leaks from minds — dreams, messages, faces.

Choose one (first try is FREE):

🌙 DreamFlix — send your dream, get hidden meaning + cinematic photo
💬 WhatDidTheyMean — forward a chat, I'll tell you what they REALLY meant + what to reply
👴 OldMe — send a selfie, meet your 80-year-old self

Tap a button 👇
_Entertainment only. Not medical or psychological advice._"""

PAYWALL = f"""🔒 Your free reveal is used.

MINDLEAK Full Access = {PRICE} / month
Unlimited dreams + intents + old-self.

💰 Pay to (TRC20):
`{PAY_WALLET}`

Then send your TX hash / screenshot here. You will be activated within 12h."""

KB = {"keyboard": [
[{"text":"🌙 Dream"}, {"text":"💬 Their Intent"}],
[{"text":"👴 Old Me"}, {"text":"🔓 Unlock 9.9$"}]
], "resize_keyboard": True}

def api(method, data=None, files=None):
    r = requests.post(API+method, data=data, files=files, timeout=30)
    try: return r.json()
    except: return {}

def send_msg(chat, text, md=True):
    import json
    d = {"chat_id": chat, "text": text, "reply_markup": json.dumps(KB)}
    if md: d["parse_mode"] = "Markdown"
    return api("sendMessage", d)

def send_photo(chat, photo_url, caption=""):
    return api("sendPhoto", {"chat_id": chat, "photo": photo_url, "caption": caption[:900]})

def get_user(uid):
    cur = con.execute("SELECT dream_free,chat_free,old_free,paid FROM users WHERE user_id=?", (uid,))
    row = cur.fetchone()
    if not row:
        con.execute("INSERT INTO users(user_id) VALUES(?)", (uid,)); con.commit()
        return [1,1,1,0]
    return list(row)

def use_credit(uid, kind):
    u = get_user(uid)
    if u[3] == 1: return True
    idx = {"dream":0,"chat":1,"old":2}[kind]
    if u[idx] > 0:
        col = ["dream_free","chat_free","old_free"][idx]
        con.execute(f"UPDATE users SET {col}={col}-1 WHERE user_id=?", (uid,)); con.commit()
        return True
    return False

def llm(system, user_text, fallback):
    if not OPENAI_API_KEY:
        return fallback
    try:
        h = {"Authorization": f"Bearer {OPENAI_API_KEY}"}
        body = {"model":"gpt-4o-mini","messages":[
            {"role":"system","content":system},
            {"role":"user","content":user_text}], "temperature":0.9, "max_tokens":500}
        r = requests.post(f"{OPENAI_BASE}/chat/completions", json=body, headers=h, timeout=40)
        j = r.json()
        return j["choices"][0]["message"]["content"].strip()
    except Exception as e:
        print("LLM error:", e)
        return fallback

def dream_meaning(dream):
    fb = f"""🌙 YOUR DREAM DECODED:

You dreamed: "{dream[:120]}..."

1. Surface: your brain is cleaning stress.
2. Hidden: you want a decision you've been delaying.
3. Action for tomorrow: write the one message you've been avoiding, then sleep 30 min earlier.

Save this. Dreams repeat until you listen. 👁️
Want tomorrow's dream decoded? Unlock Full Access."""
    return llm("You are MINDLEAK, a Jungian + neuroscience dream interpreter. Short, emotional, viral tone. 120 words max. End with one action. No diagnosis.", dream, fb)

def intent_meaning(chat_text):
    fb = f"""💬 WHAT THEY REALLY MEANT:

Their words: "{chat_text[:150]}..."

Truth: They like you but fear rejection. That short reply = testing you, not rejecting you.

Reply exactly this:
"haha I felt that. so what would you do if you weren't overthinking? 😏"

Copy-paste it. Then wait. Don't double-text.
Want me to craft your next 3 replies? Unlock Full Access."""
    return llm("You are MINDLEAK intent reader for Gen-Z dating/chats. Analyze subtext + attachment style. Give: 1) what they really meant 2) exact copy-paste reply 3) one don't-do. 130 words, playful.", chat_text, fb)

def old_letter():
    fb = """👴 LETTER FROM YOUR 80-YEAR-OLD SELF:

"Hey kid, it's me at 80. Stop worrying about being liked. I wish you'd traveled more, called mom more, and started that thing sooner. You're doing better than you think. Drink water. Go for a walk today — future me thanks you."

Share your old-self photo. Everyone cries at this one. 🥺"""
    return llm("You are the user's 80-year-old self writing a short emotional letter. Nostalgic, kind, 110 words max.", "write the letter", fb)

def dream_image(dream):
    short = "cinematic dreamlike scene, surreal, ultra detailed, moody lighting, " + dream[:180]
    q = urllib.parse.quote(short)
    seed = random.randint(1,999999)
    return f"https://image.pollinations.ai/prompt/{q}?width=1024&height=1024&nologo=true&seed={seed}"

def old_image():
    seed = random.randint(1,999999)
    q = urllib.parse.quote("very old 80 year old person portrait, kind wrinkled face, white hair, cinematic, warm light, photorealistic")
    return f"https://image.pollinations.ai/prompt/{q}?width=1024&height=1024&nologo=true&seed={seed}"

def handle(uid, chat, text, has_photo=False, photo_id=None):
    get_user(uid)
    st = states.get(uid, "")
    cmd = text.split("@")[0].split(" ")[0].strip() if text else ""

    # --- admin & utility commands (phone-only management) ---
    if cmd == "/id":
        return send_msg(chat, f"Your ID: `{uid}`\nChat: `{chat}`")

    if cmd == "/stats" and ADMIN_ID and uid == ADMIN_ID:
        cur = con.execute("SELECT COUNT(*), SUM(paid) FROM users")
        total, paid = cur.fetchone()
        return send_msg(chat, f"📊 Users: {total or 0} | Paid: {paid or 0}")

    if cmd.startswith("/approve") and ADMIN_ID and uid == ADMIN_ID:
        parts = text.split()
        if len(parts) < 2:
            return send_msg(chat, "Usage: `/approve 123456789`")
        try:
            target = int(parts[1])
            con.execute("INSERT OR IGNORE INTO users(user_id) VALUES(?)", (target,))
            con.execute("UPDATE users SET paid=1 WHERE user_id=?", (target,))
            con.commit()
            try: send_msg(target, "✅ Payment confirmed! Full Access unlocked. Enjoy 👁️")
            except: pass
            return send_msg(chat, f"✅ Approved `{target}`")
        except Exception as e:
            return send_msg(chat, f"Error: {e}")

    if cmd in ("/start",):
        states[uid] = ""
        return send_msg(chat, WELCOME)

    if cmd in ("/help",):
        states[uid] = ""
        return send_msg(chat, WELCOME + "\n\nCommands:\n/dream\n/intent\n/oldme\n/unlock")

    if cmd in ("/dream",) or text == "🌙 Dream":
        states[uid] = "awaiting_dream"
        return send_msg(chat, "🌙 Send me last night's dream in 1-3 sentences. I will film it for you. 🎬")

    if cmd in ("/intent",) or text == "💬 Their Intent":
        states[uid] = "awaiting_chat"
        return send_msg(chat, "💬 Forward or paste the chat screenshot text (his/her message). I'll tell you what they REALLY meant + what to reply.")

    if cmd in ("/oldme",) or text == "👴 Old Me":
        states[uid] = "awaiting_photo"
        return send_msg(chat, "👴 Send a clear selfie (as Photo). I'll show you at 80 + a letter from your future self.")

    if cmd in ("/unlock",) or text == "🔓 Unlock 9.9$":
        return send_msg(chat, PAYWALL)

    # TX hash -> notify user + admin
    t_nospace = text.replace(" ", "")
    if len(text) > 20 and ("0x" in text or "TX" in text.upper() or "hash" in text.lower() or (t_nospace.isalnum() and len(text) > 30)):
        send_msg(chat, "✅ Received! Checking payment. If valid you will be activated within 12h. Meanwhile enjoy free reveals. 👁️")
        print(f"PAYMENT CLAIM from {uid}: {text}")
        if ADMIN_ID and ADMIN_ID != uid:
            try: send_msg(ADMIN_ID, f"💰 Payment claim from `{uid}`:\n{text[:500]}\n\nTo approve:\n`/approve {uid}`")
            except: pass
        return

    if st == "awaiting_dream" and len(text) > 3:
        if not use_credit(uid, "dream"):
            states[uid] = ""
            return send_msg(chat, PAYWALL)
        send_msg(chat, "👁️ Reading your dream... filming it... 🎬")
        m = dream_meaning(text)
        img = dream_image(text)
        try: send_photo(chat, img, "Your dream, filmed. 🎬")
        except: pass
        states[uid] = ""
        return send_msg(chat, m + "\n\n_Make another? Tap 🌙 Dream_")

    if st == "awaiting_chat" and len(text) > 2:
        if not use_credit(uid, "chat"):
            states[uid] = ""
            return send_msg(chat, PAYWALL)
        send_msg(chat, "👁️ Reading between lines...")
        states[uid] = ""
        return send_msg(chat, intent_meaning(text))

    # Any photo = OldMe (stateless, survives restarts/sleep)
    if has_photo:
        if not use_credit(uid, "old"):
            states[uid] = ""
            return send_msg(chat, PAYWALL)
        send_msg(chat, "👴 Traveling to 2055... meeting your 80-year-old self...")
        try:
            res = send_photo(chat, old_image(), "You at 80. 🥺")
            if not res.get("ok"):
                print("sendPhoto failed:", res)
                send_msg(chat, "⚠️ Image server was busy, but here is your letter anyway 👇")
        except Exception as e:
            print("old image error:", e)
            send_msg(chat, "⚠️ Image server was busy, but here is your letter anyway 👇")
        states[uid] = ""
        return send_msg(chat, old_letter())

    if st == "awaiting_photo" and not has_photo:
        return send_msg(chat, "Please send a SELFIE as a Photo (not File) 📸\nTap 📎 > Photo > choose from gallery.")

    return send_msg(chat, "Tap one 👇\n🌙 Dream | 💬 Their Intent | 👴 Old Me")

# keep-alive web server so free hosts (Render/Replit) don't kill the worker
def keep_alive():
    port = int(os.getenv("PORT", "10000"))
    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200); self.end_headers()
            self.wfile.write(b"MINDLEAK alive")
        def log_message(self, *a): pass
    try:
        HTTPServer(("0.0.0.0", port), H).serve_forever()
    except Exception as e:
        print("keep_alive:", e)

def main():
    threading.Thread(target=keep_alive, daemon=True).start()
    print("MINDLEAK running... Ctrl+C to stop")
    off = 0
    while True:
        try:
            j = api("getUpdates", {"offset": off, "timeout": 30})
            for up in j.get("result", []):
                off = up["update_id"] + 1
                msg = up.get("message") or {}
                chat = msg.get("chat", {}).get("id")
                uid = msg.get("from", {}).get("id")
                if not chat: continue
                txt = (msg.get("text") or msg.get("caption") or "").strip()
                ph = msg.get("photo")
                doc = msg.get("document") or {}
                is_img_doc = isinstance(doc, dict) and str(doc.get("mime_type","")).startswith("image/")
                if ph:
                    handle(uid, chat, txt or "", has_photo=True, photo_id=ph[-1]["file_id"])
                elif is_img_doc:
                    handle(uid, chat, txt or "", has_photo=True, photo_id=None)
                elif txt:
                    handle(uid, chat, txt)
                elif doc:
                    send_msg(chat, "Please resend that as a Photo 📸\nTap 📎 > Photo (not File), then choose your selfie.")
        except Exception as e:
            print("loop error:", e); time.sleep(3)

if __name__ == "__main__":
    main()
