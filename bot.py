from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, ContextTypes, MessageHandler, filters, CallbackQueryHandler
import asyncio
import json
import os
import io
import random
import time
import urllib.request
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

# ⬇️ فقط این دو خط رو با اطلاعات خودت پر کن ⬇️
TOKEN = "8954928840:AAEnxOYM5D4YlZ9AQQTnVWnZzjjvZNH-hyg"
OWNER_ID = 8217242114

DB_FILE = "db.json"
WAITING_FOR = {}
TEMP_DATA = {}
active_tasks = {}

# ================== دیتابیس ==================
def load_db():
    if os.path.exists(DB_FILE):
        with open(DB_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}

def save_db(data):
    with open(DB_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

db = load_db()

async def is_admin(update: Update, context: ContextTypes.DEFAULT_TYPE):
    return update.effective_user.id in db.get("allowed_admins", [OWNER_ID])

# ================== دکمه شیشه‌ای جمع‌آوری ==================
def get_done_keyboard(uid, kind):
    return InlineKeyboardMarkup([[InlineKeyboardButton("✅ تموم شد، ذخیره کن", callback_data=f"done_{kind}_{uid}")]])

async def start_collect(update, context, kind):
    if update.effective_chat.type != "private":
        return await update.message.reply_text("⚠️ فقط توی چت خصوصی ربات کار می‌کنه.")
    if not await is_admin(update, context): return
    uid = update.effective_user.id
    WAITING_FOR[uid] = kind
    TEMP_DATA[uid] = []
    texts = {"text": "📝 هر متنی می‌خوای بفرست...", "gif": "🎬 هر گیفی...", "sticker": "🖼️ هر استیکری...", "photo": "📸 هر عکسی...", "video": "🎥 هر ویدیویی..."}
    await update.message.reply_text(texts.get(kind, "شروع شد..."), reply_markup=get_done_keyboard(uid, kind))

async def cmd_text(update, context): await start_collect(update, context, "text")
async def cmd_gif(update, context): await start_collect(update, context, "gif")
async def cmd_sticker(update, context): await start_collect(update, context, "sticker")
async def cmd_photo(update, context): await start_collect(update, context, "photo")
async def cmd_video(update, context): await start_collect(update, context, "video")

async def handle_done(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query; await q.answer()
    parts = q.data.split("_")
    kind, uid = parts[1], int(parts[2])
    if uid != q.from_user.id: return await q.edit_message_text("⛔ مال شما نیست.")
    if uid not in WAITING_FOR: return await q.edit_message_text("⚠️ چیزی در انتظار نیست.")
    data = TEMP_DATA.pop(uid, []); del WAITING_FOR[uid]
    if not data: return await q.edit_message_text("❌ هیچ چیزی نفرستادی.")
    key = {"text": "messages", "gif": "gifs", "sticker": "stickers", "photo": "photos", "video": "videos"}[kind]
    db.setdefault(key, [])
    added = 0
    for item in data:
        if item not in db[key]: db[key].append(item); added += 1
    save_db(db)
    await q.edit_message_text(f"✅ {added} {kind} ذخیره شد. کل: {len(db[key])}")

async def handle_incoming(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    if uid not in WAITING_FOR: return
    kind = WAITING_FOR[uid]; msg = update.message
    if kind == "text" and msg.text: TEMP_DATA[uid].append(msg.text.strip())
    elif kind == "gif" and msg.animation: TEMP_DATA[uid].append(msg.animation.file_id)
    elif kind == "sticker" and msg.sticker: TEMP_DATA[uid].append(msg.sticker.file_id)
    elif kind == "photo" and msg.photo: TEMP_DATA[uid].append(msg.photo[-1].file_id)
    elif kind == "video" and msg.video: TEMP_DATA[uid].append(msg.video.file_id)
    else: return await msg.reply_text("❌ نوع نامعتبر.")
    await msg.reply_text(f"✅ دریافت شد. تعداد: {len(TEMP_DATA[uid])}")

# ================== آیدی ==================
async def cmd_id(update, context):
    if not await is_admin(update, context): return
    targets = []
    if update.message.reply_to_message:
        u = update.message.reply_to_message.from_user
        targets.append({"id": u.id, "name": u.first_name or str(u.id)})
    elif context.args:
        for arg in context.args:
            a = arg.lstrip("@")
            targets.append({"id": int(a) if a.isdigit() else f"@{a}", "name": a})
    if not targets: return await update.message.reply_text("`.انگشتش کن @user` یا ریپلای + دستور", parse_mode="Markdown")
    db.setdefault("targets", [])
    ex = [str(t["id"]) for t in db["targets"]]
    added = 0
    for t in targets:
        if str(t["id"]) not in ex: db["targets"].append(t); added += 1
    save_db(db)
    await update.message.reply_text(f"✅ {added} نفر انگشت شد. کل: {len(db['targets'])}")

# ================== منو ==================
async def cmd_menu(update, context):
    if not await is_admin(update, context): return
    kb = [
        [InlineKeyboardButton("📊 آمار", callback_data="menu_status"), InlineKeyboardButton("👥 ادمین‌ها", callback_data="menu_admins")],
        [InlineKeyboardButton("🎬 گیف‌ها", callback_data="menu_gifs"), InlineKeyboardButton("🎯 تگ‌ها", callback_data="menu_targets")],
        [InlineKeyboardButton("🛑 خاموش همه", callback_data="menu_stop"), InlineKeyboardButton("🚀 شروع اسپم", callback_data="menu_start")],
        [InlineKeyboardButton("📥 بکاپ", callback_data="menu_backup"), InlineKeyboardButton("📖 راهنما", callback_data="menu_help")],
    ]
    text = "⚙️ **پنل مدیریت ربات**\n\n"
    text += f"📊 پیام‌ها: {len(db.get('messages', []))} | 👥 ادمین‌ها: {len(db.get('allowed_admins', [OWNER_ID]))}\n"
    text += f"🎯 تگ‌ها: {len(db.get('targets', []))} | 🎬 گیف: {len(db.get('gifs', []))}\n"
    text += "⏱️ تاخیر: خودکار | 🔄 وضعیت: آماده"
    await update.message.reply_text(text, reply_markup=InlineKeyboardMarkup(kb), parse_mode="Markdown")

async def menu_handler(update, context):
    q = update.callback_query; await q.answer()
    chat_id = str(q.message.chat.id)
    if q.data == "menu_start":
        if not db.get("targets"): return await q.edit_message_text("❌ اول انگشتش کن.")
        if active_tasks.get(chat_id, {}).get("running"): return await q.edit_message_text("⚠️ قبلاً فعاله.")
        active_tasks[chat_id] = {"running": True}
        asyncio.create_task(spam_loop(chat_id, context))
        await q.edit_message_text("🚀 بکنش! (شروع شد)")
    elif q.data == "menu_stop":
        if active_tasks.get(chat_id, {}).get("running"):
            active_tasks[chat_id]["running"] = False
            await q.edit_message_text("🛑 نکنش! (متوقف شد)")
        else: await q.edit_message_text("⚠️ خاموشه.")
    elif q.data == "menu_status":
        running = active_tasks.get(chat_id, {}).get("running", False)
        await q.edit_message_text(f"📊 آیدی: {len(db.get('targets', []))} | متن: {len(db.get('messages', []))} | وضعیت: {'🟢 فعال' if running else '🔴 خاموش'}")
    elif q.data == "menu_admins":
        admins = db.get("allowed_admins", [OWNER_ID])
        await q.edit_message_text(f"👥 لیست ادمین‌ها:\n" + "\n".join([f"`{a}`" for a in admins]))
    elif q.data == "menu_gifs":
        await q.edit_message_text(f"🎬 تعداد گیف‌ها: {len(db.get('gifs', []))}")
    elif q.data == "menu_targets":
        targets = db.get("targets", [])
        if not targets: return await q.edit_message_text("📭 لیست خالیه.")
        text = "🎯 لیست تگ‌ها:\n" + "\n".join([f"{i+1}. {t['name']}" for i, t in enumerate(targets[:10])])
        await q.edit_message_text(text)
    elif q.data == "menu_help":
        await q.edit_message_text("📖 راهنما:\n`.متن` (PV) | `.گیف` (PV) | `.بکنش` | `.نکنش`\n`.انگشتش کن @user`")
    elif q.data == "menu_backup":
        try:
            backup_data = json.dumps(db, ensure_ascii=False, indent=2)
            await context.bot.send_document(
                chat_id=q.message.chat.id,
                document=io.BytesIO(backup_data.encode('utf-8')),
                filename="backup_db.json",
                caption="📥 **بکاپ اطلاعات ربات**\n\nاین فایل شامل تمام متن‌ها، آیدی‌ها و محتوای ذخیره شده است."
            )
            await q.edit_message_text("✅ فایل بکاپ ارسال شد.")
        except Exception as e:
            await q.edit_message_text(f"❌ خطا: {e}")

# ================== حلقه اسپم ==================
async def spam_loop(chat_id, context):
    sent = 0; consecutive_errors = 0
    while active_tasks.get(chat_id, {}).get("running"):
        messages, gifs, stickers, photos, videos = db.get("messages", []), db.get("gifs", []), db.get("stickers", []), db.get("photos", []), db.get("videos", [])
        targets = db.get("targets", [])
        if not targets: break
        tags = ""
        for t in targets:
            if isinstance(t["id"], str) and t["id"].startswith("@"): tags += f'<a href="https://t.me/{t["id"][1:]}">{t["name"]}</a> '
            elif isinstance(t["id"], int): tags += f'<a href="tg://user?id={t["id"]}">{t["name"]}</a> '
        kinds = []
        if messages: kinds.append("text")
        if gifs: kinds.append("gif")
        if stickers: kinds.append("sticker")
        if photos: kinds.append("photo")
        if videos: kinds.append("video")
        kind = random.choice(kinds)
        try:
            send_args = {"chat_id": int(chat_id), "parse_mode": "HTML"}
            if kind == "text": msg = await context.bot.send_message(text=f"{tags} {random.choice(messages)}", **send_args)
            elif kind == "gif": msg = await context.bot.send_animation(animation=random.choice(gifs), caption=f"{tags} {random.choice(messages) if messages else ''}".strip(), **send_args)
            elif kind == "sticker": msg = await context.bot.send_sticker(sticker=random.choice(stickers), **send_args)
            elif kind == "photo": msg = await context.bot.send_photo(photo=random.choice(photos), caption=f"{tags} {random.choice(messages) if messages else ''}".strip(), **send_args)
            elif kind == "video": msg = await context.bot.send_video(video=random.choice(videos), caption=f"{tags} {random.choice(messages) if messages else ''}".strip(), **send_args)
            sent += 1; consecutive_errors = 0
        except Exception as e:
            if "Flood" in str(e) or "Too Many" in str(e):
                consecutive_errors += 1; await asyncio.sleep(30)
            elif "Forbidden" in str(e): active_tasks[chat_id]["running"] = False; return
        delay = random.uniform(6, 12)
        if consecutive_errors > 0: delay += consecutive_errors * 5
        for _ in range(int(delay)):
            if not active_tasks.get(chat_id, {}).get("running"): return
            await asyncio.sleep(1)

async def cmd_start(update, context):
    if not await is_admin(update, context): return
    chat_id = str(update.effective_chat.id)
    if not db.get("targets"): return await update.message.reply_text("❌ اول انگشتش کن.")
    if active_tasks.get(chat_id, {}).get("running"): return await update.message.reply_text("⚠️ قبلاً فعاله.")
    active_tasks[chat_id] = {"running": True}
    asyncio.create_task(spam_loop(chat_id, context))
    await update.message.reply_text("🚀 بکنش! (شروع شد)")

async def cmd_stop(update, context):
    chat_id = str(update.effective_chat.id)
    if active_tasks.get(chat_id, {}).get("running"):
        active_tasks[chat_id]["running"] = False
        await update.message.reply_text("🛑 نکنش! (متوقف شد)")

# ================== راهنما ==================
async def cmd_help(update, context):
    text = (
        "╭──────────────────╮\n"
        "   🤖 **راهنمای ربات**\n"
        "╰──────────────────╯\n\n"
        "🚀 `.بکنش` ➔ شروع اسپم\n"
        "🛑 `.نکنش` ➔ توقف\n"
        "📊 `.منو` ➔ پنل مدیریت\n"
        "🎯 `.انگشتش کن @user` ➔ ذخیره آیدی\n"
        "📝 `.متن` ➔ جمع‌آوری متن (PV)\n"
        "🎬 `.گیف` ➔ جمع‌آوری گیف (PV)\n"
        "🖼️ `.استیکر` ➔ جمع‌آوری استیکر (PV)\n"
        "📸 `.عکس` ➔ جمع‌آوری عکس (PV)\n"
        "🎥 `.ویدیو` ➔ جمع‌آوری ویدیو (PV)\n"
    )
    await update.message.reply_text(text, parse_mode="Markdown")

# ================== مسیریابی ==================
async def handle_text_cmds(update, context):
    t = update.message.text
    if not t.startswith("."): return
    parts = t[1:].split()
    if not parts: return
    cmd = parts[0]
    if cmd == "انگشتش" and parts[1:] and parts[1] == "کن": context.args = parts[2:]
    else: context.args = parts[1:]
    cmd_clean = cmd.replace(" ", "_").strip()
    routes = {
        "متن": cmd_text, "گیف": cmd_gif, "استیکر": cmd_sticker, "عکس": cmd_photo, "ویدیو": cmd_video,
        "بکنش": cmd_start, "نکنش": cmd_stop, "منو": cmd_menu, "راهنما": cmd_help,
    }
    if cmd_clean in ["انگشتش", "انگشتش_کن", "ایدی", "id"]: await cmd_id(update, context)
    elif cmd_clean in routes: await routes[cmd_clean](update, context)

# ================== سرور فیک برای رندر ==================
class HC(BaseHTTPRequestHandler):
    def do_GET(self): self.send_response(200); self.end_headers(); self.wfile.write(b"OK")

def run_server():
    port = int(os.environ.get("PORT", 8080))
    HTTPServer(("0.0.0.0", port), HC).serve_forever()

def keep_alive():
    while True:
        time.sleep(300)
        try: urllib.request.urlopen(f"http://127.0.0.1:{int(os.environ.get('PORT', 8080))}")
        except: pass

# ================== اجرا ==================
def main():
    threading.Thread(target=run_server, daemon=True).start()
    app = Application.builder().token(TOKEN).build()
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND & filters.Regex(r'^\.'), handle_text_cmds))
    app.add_handler(CallbackQueryHandler(handle_done, pattern="^done_"))
    app.add_handler(CallbackQueryHandler(menu_handler, pattern="^menu_"))
    app.add_handler(MessageHandler(filters.ALL & ~filters.COMMAND & ~filters.Regex(r'^\.'), handle_incoming))
    print("✅ ربات روشن شد...")
    app.run_polling()

if __name__ == "__main__":
    main()
