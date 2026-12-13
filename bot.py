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
    
    if uid in WAITING_FOR and WAITING_FOR[uid] == "restore":
        if update.message.document:
            try:
                file = await update.message.document.get_file()
                file_bytes = await file.download_as_bytearray()
                new_data = json.loads(file_bytes.decode("utf-8"))
                global db
                db = new_data
                save_db(db)
                del WAITING_FOR[uid]
                await update.message.reply_text(
                    "✅ **اطلاعات با موفقیت بازیابی شد!**\n\n"
                    f"📝 متن‌ها: {len(db.get('messages', []))}\n"
                    f"🎯 آیدی‌ها: {len(db.get('targets', []))}\n"
                    f"🎬 گیف‌ها: {len(db.get('gifs', []))}\n"
                    f"📸 عکس‌ها: {len(db.get('photos', []))}\n"
                    f"🖼️ استیکرها: {len(db.get('stickers', []))}\n"
                    f"🎥 ویدیوها: {len(db.get('videos', []))}"
                )
            except Exception as e:
                await update.message.reply_text(f"❌ خطا در بازیابی: {e}")
            return
        else:
            await update.message.reply_text("⚠️ لطفاً فایل `backup_db.json` رو بفرست.")
            return

    if uid not in WAITING_FOR: return
    kind = WAITING_FOR[uid]; msg = update.message
    if kind == "text" and msg.text: TEMP_DATA[uid].append(msg.text.strip())
    elif kind == "gif" and msg.animation: TEMP_DATA[uid].append(msg.animation.file_id)
    elif kind == "sticker" and msg.sticker: TEMP_DATA[uid].append(msg.sticker.file_id)
    elif kind == "photo" and msg.photo: TEMP_DATA[uid].append(msg.photo[-1].file_id)
    elif kind == "video" and msg.video: TEMP_DATA[uid].append(msg.video.file_id)
    else: return await msg.reply_text("❌ نوع نامعتبر.")
    await msg.reply_text(f"✅ دریافت شد. تعداد: {len(TEMP_DATA[uid])}")

# ================== صف شنود خودکار ==================
auto_reply_queue = []

async def auto_reply_worker(context: ContextTypes.DEFAULT_TYPE):
    while True:
        if auto_reply_queue:
            reply_func, tag_html, text = auto_reply_queue.pop(0)
            try:
                await reply_func(f"{tag_html} {text}", parse_mode="HTML")
                await asyncio.sleep(random.uniform(3, 5))
            except Exception as e:
                if "Flood" in str(e) or "Too Many" in str(e):
                    await asyncio.sleep(30)
                print(f"خطا در ریپلای خودکار: {e}")
        else:
            await asyncio.sleep(1)

async def auto_reply_listener(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_chat.type not in ["group", "supergroup"]:
        return
    if update.effective_user.id == context.bot.id:
        return
    targets = db.get("targets", [])
    is_target = False
    target_info = None
    for t in targets:
        if t["id"] == update.effective_user.id:
            is_target = True
            target_info = t
            break
        if isinstance(t["id"], str) and t["id"].startswith("@"):
            if update.effective_user.username and f"@{update.effective_user.username}" == t["id"]:
                is_target = True
                target_info = t
                break
    if not is_target or not target_info:
        return
    messages = db.get("messages", [])
    if not messages:
        return
    text = random.choice(messages)
    if isinstance(target_info["id"], str) and target_info["id"].startswith("@"):
        tag_html = f'<a href="https://t.me/{target_info["id"][1:]}">{target_info["name"]}</a>'
    else:
        tag_html = f'<a href="tg://user?id={target_info["id"]}">{target_info["name"]}</a>'
    auto_reply_queue.append((update.message.reply_text, tag_html, text))

# ================== مدیریت گروه‌ها ==================
async def cmd_register_group(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await is_admin(update, context): return
    if update.effective_chat.type not in ["group", "supergroup"]:
        return await update.message.reply_text("⚠️ این دستور فقط توی گروه کار می‌کنه.")
    chat_id = update.effective_chat.id
    title = update.effective_chat.title or "بدون اسم"
    db.setdefault("known_groups", [])
    for g in db["known_groups"]:
        if g["id"] == chat_id:
            return await update.message.reply_text("⚠️ این گروه قبلاً ثبت شده.")
    db["known_groups"].append({"id": chat_id, "title": title})
    save_db(db)
    await update.message.reply_text(f"✅ گروه «{title}» ثبت شد.")

async def cmd_register_link(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await is_admin(update, context): return
    if not context.args:
        return await update.message.reply_text("فرمت: `.ثبت_لینک @username`", parse_mode="Markdown")
    link = context.args[0]
    if "t.me/" in link:
        username = link.split("t.me/")[-1].split("/")[0]
    else:
        username = link.lstrip("@")
    db.setdefault("known_groups", [])
    for g in db["known_groups"]:
        if g.get("username") == username:
            return await update.message.reply_text("⚠️ این گروه قبلاً ثبت شده.")
    db["known_groups"].append({"id": f"@{username}", "title": username, "username": username})
    save_db(db)
    await update.message.reply_text(f"✅ گروه «{username}» با لینک ثبت شد.")

async def cmd_my_groups(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await is_admin(update, context): return
    groups = db.get("known_groups", [])
    if not groups:
        return await update.message.reply_text("📭 هنوز گروهی ثبت نشده.\n\nبرای ثبت: ربات رو به گروه اضافه کن و `.ثبت` بزن، یا از `.ثبت_لینک` استفاده کن.")
    text = "📋 **لیست گروه‌ها:**\n\n"
    keyboard = []
    for i, g in enumerate(groups):
        text += f"{i+1}. {g['title']}\n"
        keyboard.append([InlineKeyboardButton(f"🚀 شروع در {g['title']}", callback_data=f"startin_{g['id']}")])
    await update.message.reply_text(text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")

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

# ================== نمایش و پاک کردن لیست‌ها ==================
async def list_items(update, context, key, title):
    if not await is_admin(update, context): return
    items = db.get(key, [])
    if not items: return await update.message.reply_text("📭 لیست خالیه.")
    text = f"**{title}**\n\n"
    for i, item in enumerate(items, 1):
        preview = item if key == "messages" else f"`{item[:20]}...`"
        text += f"{i}. {preview}\n"
    await update.message.reply_text(text, parse_mode="Markdown")

async def cmd_texts_list(update, context): await list_items(update, context, "messages", "📝 لیست متن‌ها")
async def cmd_gifs_list(update, context): await list_items(update, context, "gifs", "🎬 لیست گیف‌ها")
async def cmd_stickers_list(update, context): await list_items(update, context, "stickers", "🖼️ لیست استیکرها")
async def cmd_photos_list(update, context): await list_items(update, context, "photos", "📸 لیست عکس‌ها")
async def cmd_videos_list(update, context): await list_items(update, context, "videos", "🎥 لیست ویدیوها")

async def clear_items(update, context, key, name):
    if not await is_admin(update, context): return
    if key in db:
        del db[key]
        save_db(db)
        await update.message.reply_text(f"🗑️ لیست {name} پاک شد.")
    else:
        await update.message.reply_text("❌ لیستی برای پاک کردن وجود ندارد.")

async def cmd_clear_texts(update, context): await clear_items(update, context, "messages", "متن‌ها")
async def cmd_clear_gifs(update, context): await clear_items(update, context, "gifs", "گیف‌ها")
async def cmd_clear_stickers(update, context): await clear_items(update, context, "stickers", "استیکرها")
async def cmd_clear_photos(update, context): await clear_items(update, context, "photos", "عکس‌ها")
async def cmd_clear_videos(update, context): await clear_items(update, context, "videos", "ویدیوها")

# ================== منو ==================
async def cmd_menu(update, context):
    if not await is_admin(update, context): return
    kb = [
        [InlineKeyboardButton("📊 آمار", callback_data="menu_status"), InlineKeyboardButton("👥 ادمین‌ها", callback_data="menu_admins")],
        [InlineKeyboardButton("🎬 گیف‌ها", callback_data="menu_gifs"), InlineKeyboardButton("🎯 تگ‌ها", callback_data="menu_targets")],
        [InlineKeyboardButton("📋 گروه‌ها", callback_data="menu_my_groups"), InlineKeyboardButton("📖 راهنما", callback_data="menu_help")],
        [InlineKeyboardButton("🛑 خاموش همه", callback_data="menu_stop"), InlineKeyboardButton("🚀 شروع اسپم", callback_data="menu_start")],
        [InlineKeyboardButton("📥 بکاپ", callback_data="menu_backup"), InlineKeyboardButton("♻️ بازیابی", callback_data="menu_restore")],
    ]
    text = "⚙️ **پنل مدیریت ربات**\n\n"
    text += f"📊 پیام‌ها: {len(db.get('messages', []))} | 👥 ادمین‌ها: {len(db.get('allowed_admins', [OWNER_ID]))}\n"
    text += f"🎯 تگ‌ها: {len(db.get('targets', []))} | 🎬 گیف: {len(db.get('gifs', []))}\n"
    text += f"📋 گروه‌ها: {len(db.get('known_groups', []))} | ⏱️ تاخیر: خودکار"
    await update.message.reply_text(text, reply_markup=InlineKeyboardMarkup(kb), parse_mode="Markdown")

# ================== هندلر منو ==================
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
        else: 
            await q.edit_message_text("⚠️ خاموشه.")
            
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
        if not targets: 
            return await q.edit_message_text("📭 لیست خالیه.")
        text = "🎯 **لیست تگ‌ها:**\n\n"
        keyboard = []
        for i, t in enumerate(targets):
            text += f"{i+1}. {t['name']} (`{t['id']}`)\n"
            keyboard.append([InlineKeyboardButton(f"🗑️ حذف {t['name']}", callback_data=f"del_id_{i}")])
        keyboard.append([InlineKeyboardButton("🔙 برگشت به منو", callback_data="menu_back")])
        await q.edit_message_text(text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")
        
    elif q.data == "menu_my_groups":
        await cmd_my_groups(q.message, context)
        
    elif q.data.startswith("startin_"):
        target_id = q.data.split("_")[1]
        if not db.get("targets"): 
            return await q.edit_message_text("❌ اول انگشتش کن.")
        if active_tasks.get(str(target_id), {}).get("running"):
            return await q.edit_message_text("⚠️ قبلاً فعاله.")
        active_tasks[str(target_id)] = {"running": True}
        asyncio.create_task(spam_loop(str(target_id), context))
        await q.edit_message_text(f"🚀 شروع شد در گروه مورد نظر!")
        
    elif q.data == "menu_back":
        kb = [
            [InlineKeyboardButton("📊 آمار", callback_data="menu_status"), InlineKeyboardButton("👥 ادمین‌ها", callback_data="menu_admins")],
            [InlineKeyboardButton("🎬 گیف‌ها", callback_data="menu_gifs"), InlineKeyboardButton("🎯 تگ‌ها", callback_data="menu_targets")],
            [InlineKeyboardButton("📋 گروه‌ها", callback_data="menu_my_groups"), InlineKeyboardButton("📖 راهنما", callback_data="menu_help")],
            [InlineKeyboardButton("🛑 خاموش همه", callback_data="menu_stop"), InlineKeyboardButton("🚀 شروع اسپم", callback_data="menu_start")],
            [InlineKeyboardButton("📥 بکاپ", callback_data="menu_backup"), InlineKeyboardButton("♻️ بازیابی", callback_data="menu_restore")],
        ]
        text = "⚙️ **پنل مدیریت ربات**\n\n"
        text += f"📊 پیام‌ها: {len(db.get('messages', []))} | 👥 ادمین‌ها: {len(db.get('allowed_admins', [OWNER_ID]))}\n"
        text += f"🎯 تگ‌ها: {len(db.get('targets', []))} | 🎬 گیف: {len(db.get('gifs', []))}\n"
        text += f"📋 گروه‌ها: {len(db.get('known_groups', []))} | ⏱️ تاخیر: خودکار"
        await q.edit_message_text(text, reply_markup=InlineKeyboardMarkup(kb), parse_mode="Markdown")
        
    elif q.data == "menu_help":
        await q.edit_message_text("📖 راهنما:\n`.متن` (PV) | `.گیف` (PV) | `.بکنش` | `.نکنش`\n`.انگشتش کن @user` | `.ثبت`")
        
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
            
    elif q.data == "menu_restore":
        WAITING_FOR[q.from_user.id] = "restore"
        await q.edit_message_text("♻️ **حالت بازیابی فعال شد.**\n\nحالا فایل `backup_db.json` رو برام بفرست تا اطلاعات رو برگردونم.")

# ================== هندلر حذف تگ ==================
async def handle_delete_id(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    if not await is_admin(update, context):
        return await query.edit_message_text("⛔ فقط سازنده ربات.")
    try:
        index = int(query.data.split("_")[2])
        targets = db.get("targets", [])
        if index < 0 or index >= len(targets):
            return await query.edit_message_text("❌ این آیدی دیگه وجود نداره.")
        removed = targets.pop(index)
        db["targets"] = targets
        save_db(db)
        await query.edit_message_text(f"🗑️ {removed['name']} با موفقیت حذف شد. کل: {len(targets)}")
    except Exception as e:
        await query.edit_message_text(f"❌ خطا: {e}")

# ================== مدیریت ادمین‌ها ==================
async def cmd_add_admin(update, context):
    if update.effective_user.id != OWNER_ID: 
        return await update.message.reply_text("⛔ فقط سازنده اصلی.")
    if not context.args: 
        return await update.message.reply_text("فرمت: `.ادمین 123456789`", parse_mode="Markdown")
    try:
        nid = int(context.args[0])
        admins = db.get("allowed_admins", [OWNER_ID])
        if nid not in admins:
            admins.append(nid)
            db["allowed_admins"] = admins
            save_db(db)
            await update.message.reply_text(f"✅ {nid} ادمین شد.")
        else:
            await update.message.reply_text("⚠️ از قبل ادمین هست.")
    except ValueError:
        await update.message.reply_text("❌ آیدی باید عدد باشه.")

async def cmd_remove_admin(update, context):
    if update.effective_user.id != OWNER_ID:
        return await update.message.reply_text("⛔ فقط سازنده اصلی.")
    if not context.args:
        return await update.message.reply_text("فرمت: `.حذف_ادمین 123456789`", parse_mode="Markdown")
    try:
        rid = int(context.args[0])
        admins = db.get("allowed_admins", [OWNER_ID])
        if rid == OWNER_ID:
            return await update.message.reply_text("❌ نمی‌تونی خودت رو حذف کنی.")
        if rid in admins:
            admins.remove(rid)
            db["allowed_admins"] = admins
            save_db(db)
            await update.message.reply_text(f"🗑️ {rid} حذف شد.")
        else:
            await update.message.reply_text("⚠️ این کاربر ادمین نیست.")
    except ValueError:
        await update.message.reply_text("❌ آیدی باید عدد باشه.")

# ================== حلقه اسپم ==================
async def spam_loop(chat_id, context):
    sent = 0; consecutive_errors = 0
    while active_tasks.get(chat_id, {}).get("running"):
        messages, gifs, stickers, photos, videos = db.get("messages", []), db.get("gifs", []), db.get("stickers", []), db.get("photos", []), db.get("videos", [])
        targets = db.get("targets", [])
        if not targets: break
        
        tags_text = ""
        display_name = random.choice(messages) if messages else None
        for t in targets:
            name_to_show = display_name if display_name else t['name']
            if isinstance(t["id"], str) and t["id"].startswith("@"):
                tags_text += f'<a href="https://t.me/{t["id"][1:]}">{name_to_show}</a> '
            elif isinstance(t["id"], int):
                tags_text += f'<a href="tg://user?id={t["id"]}">{name_to_show}</a> '
        
        kinds = []
        if messages: kinds.append("text")
        if gifs: kinds.append("gif")
        if stickers: kinds.append("sticker")
        if photos: kinds.append("photo")
        if videos: kinds.append("video")
        kind = random.choice(kinds)
        try:
            send_args = {"chat_id": chat_id, "parse_mode": "HTML"}
            if kind == "text": 
                msg = await context.bot.send_message(text=f"{tags_text} {random.choice(messages) if messages else ''}".strip(), **send_args)
            elif kind == "gif": 
                msg = await context.bot.send_animation(animation=random.choice(gifs), caption=f"{tags_text} {random.choice(messages) if messages else ''}".strip(), **send_args)
            elif kind == "sticker": 
                msg = await context.bot.send_sticker(sticker=random.choice(stickers), **send_args)
            elif kind == "photo": 
                msg = await context.bot.send_photo(photo=random.choice(photos), caption=f"{tags_text} {random.choice(messages) if messages else ''}".strip(), **send_args)
            elif kind == "video": 
                msg = await context.bot.send_video(video=random.choice(videos), caption=f"{tags_text} {random.choice(messages) if messages else ''}".strip(), **send_args)
            sent += 1; consecutive_errors = 0
        except Exception as e:
            if "Flood" in str(e) or "Too Many" in str(e):
                consecutive_errors += 1; await asyncio.sleep(30)
            elif "Forbidden" in str(e) or "chat not found" in str(e): 
                active_tasks[chat_id]["running"] = False; return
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
        "🎥 `.ویدیو` ➔ جمع‌آوری ویدیو (PV)\n\n"
        "📋 **مدیریت گروه‌ها:**\n"
        "`.ثبت` ➔ ثبت گروه فعلی\n"
        "`.ثبت_لینک @user` ➔ ثبت با لینک\n"
        "`.گروه‌ها` ➔ نمایش لیست گروه‌ها\n\n"
        "📝 `.متن‌ها` | `.پاک_متن`\n"
        "🎬 `.لیست_گیف` | `.پاک_گیف`\n"
        "🖼️ `.لیست_استیکر` | `.پاک_استیکر`\n"
        "📸 `.لیست_عکس` | `.پاک_عکس`\n"
        "🎥 `.لیست_ویدیو` | `.پاک_ویدیو`\n\n"
        "👑 `.ادمین 123` | `.حذف_ادمین 123`\n"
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
        "متن‌ها": cmd_texts_list, "لیست_گیف": cmd_gifs_list, "لیست_استیکر": cmd_stickers_list,
        "لیست_عکس": cmd_photos_list, "لیست_ویدیو": cmd_videos_list,
        "پاک_متن": cmd_clear_texts, "پاک_گیف": cmd_clear_gifs, "پاک_استیکر": cmd_clear_stickers,
        "پاک_عکس": cmd_clear_photos, "پاک_ویدیو": cmd_clear_videos,
        "بکنش": cmd_start, "نکنش": cmd_stop, "منو": cmd_menu, "راهنما": cmd_help,
        "ادمین": cmd_add_admin, "حذف_ادمین": cmd_remove_admin,
        "ثبت": cmd_register_group, "ثبت_لینک": cmd_register_link, "گروه‌ها": cmd_my_groups,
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
    
    async def start_worker(app):
        asyncio.create_task(auto_reply_worker(app.bot))
    app.post_init = start_worker
    
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND & filters.Regex(r'^\.'), handle_text_cmds))
    app.add_handler(CallbackQueryHandler(handle_done, pattern="^done_"))
    app.add_handler(CallbackQueryHandler(menu_handler, pattern="^menu_"))
    app.add_handler(CallbackQueryHandler(handle_delete_id, pattern="^del_id_"))
    app.add_handler(MessageHandler(filters.ALL & ~filters.COMMAND & ~filters.Regex(r'^\.'), handle_incoming))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, auto_reply_listener))
    print("✅ ربات روشن شد...")
    app.run_polling()

if __name__ == "__main__":
    main()
