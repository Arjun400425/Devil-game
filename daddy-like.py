import logging
import datetime
import requests
import json
import os
import sys
import time
import traceback
import threading
import random

from telegram import Update
from telegram.ext import ApplicationBuilder, CommandHandler, ContextTypes

# ─── BOT TOKEN ───
BOT_TOKEN = "8850847696:AAFfR3G_I2VClHHaN3QdBmBysqiXjNbYTlw"

# ─── ADMIN / VIP ───
ADMIN_IDS = [7316506686]
VIP_USERS = [7316506686]
ALLOWED_GROUPS = [-1003565032579]
DAILY_LIMIT = 99999

# ─── TOKENS — tokens.json se auto-load ───
TOKEN_POOL = []
try:
    if os.path.exists("tokens.json"):
        with open("tokens.json", "r") as f:
            TOKEN_POOL = json.load(f)
        print(f"✅ Tokens loaded: {len(TOKEN_POOL)} accounts from tokens.json")
    else:
        print("⚠️ tokens.json file nahi mili! Isse same folder mein rakhna.")
except Exception as e:
    print(f"⚠️ Error loading tokens.json: {e}")

# ─── STATE ───
allowed_groups = set(ALLOWED_GROUPS)
vip_users = list(VIP_USERS)
group_usage = {}
group_limits = {}
last_reset_date = {}
user_data = {}
promotion_message = ""
command_enabled = True
current_token_index = 0
token_lock = threading.Lock()
like_history = {}
history_lock = threading.Lock()

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)

# ─── HELPERS ───
def is_group(update):
    return update.effective_chat and update.effective_chat.type in ["group", "supergroup"]

def get_today():
    return datetime.date.today().strftime("%Y-%m-%d")

def reset_if_needed(group_id):
    today = get_today()
    if last_reset_date.get(group_id) != today:
        group_usage[group_id] = 0
        last_reset_date[group_id] = today

def is_admin_or_vip(user_id):
    return (user_id in ADMIN_IDS) or (user_id in vip_users)

def is_admin(user_id):
    return user_id in ADMIN_IDS

def check_command_enabled(func):
    async def wrapper(update, context):
        if not command_enabled:
            return await update.message.reply_text("🚫 Commands disabled by admin.")
        return await func(update, context)
    return wrapper

# ─── 🔥 LIKE SEND ENGINE ───
def get_next_token():
    global current_token_index
    with token_lock:
        if not TOKEN_POOL:
            return None
        td = TOKEN_POOL[current_token_index % len(TOKEN_POOL)]
        current_token_index += 1
        return td

def send_likes_to_garena(target_uid, region, count=5):
    """Round-robin likes from token pool"""
    if not TOKEN_POOL:
        return [{"error": "No tokens"}], 0
    
    total_added = 0
    results = []
    accounts_to_use = min(count, len(TOKEN_POOL))
    
    for i in range(accounts_to_use):
        token_data = get_next_token()
        if not token_data:
            break
        
        headers = {
            "User-Agent": "Dalvik/2.1.0 (Linux; U; Android 12; SM-G998B)",
            "Content-Type": "application/json",
            "Authorization": f"Bearer {token_data['token']}"
        }
        payload = {"uid": target_uid, "token": token_data["token"]}
        url = f"https://{region.lower()}.freefiremobile.com/like/profile"
        
        try:
            r = requests.post(url, json=payload, headers=headers, timeout=30)
            data = r.json()
            if data.get("status") == 1 or str(data.get("message", "")).lower() == "success":
                total_added += 1
            results.append({"acc": token_data["uid"][:6]+"...", "status": "✅"})
        except Exception as e:
            results.append({"acc": token_data["uid"][:6]+"...", "status": "❌"})
        
        time.sleep(2)  # 2 sec gap
    
    return results, total_added

# ─── BOT COMMANDS ───
@check_command_enabled
async def start(update, context):
    user_name = update.effective_user.first_name or "User"
    await update.message.reply_text(
        f"🔥 **FREE FIRE LIKES BOT** 🔥\n\n"
        f"👤 Welcome: {user_name}\n"
        f"✅ Bot: ACTIVE\n"
        f"👑 Accounts: {len(TOKEN_POOL)}\n\n"
        f"📌 Use: `/like IND 1234567890`\n"
        f"🌍 Regions: IND, PK, BR, US, ID, SG, TH, RU, BD, VN"
    )

@check_command_enabled
async def help_command(update, context):
    await update.message.reply_text(
        "📘 **HELP**\n"
        "/like REGION UID - Send likes\n"
        "/check - Your usage\n"
        "/accounts - Total accounts\n"
        "/status - Bot status\n"
        "/groupstatus - Group stats\n"
        "/remain - Today's total users"
    )

@check_command_enabled
async def status_command(update, context):
    await update.message.reply_text(
        f"🤖 Bot: ✅ Running\n"
        f"👑 Accounts: {len(TOKEN_POOL)}\n"
        f"📊 Groups: {len(allowed_groups)}\n"
        f"⭐ VIP: {len(vip_users)}"
    )

@check_command_enabled
async def accounts_command(update, context):
    levels = [f"Lv{t.get('level','?')}" for t in TOKEN_POOL[:20]]
    msg = f"👑 **Total Accounts: {len(TOKEN_POOL)}**\n"
    msg += f"📊 Levels: {', '.join(levels)}"
    if len(TOKEN_POOL) > 20:
        msg += f"\n...and {len(TOKEN_POOL)-20} more"
    await update.message.reply_text(msg)

@check_command_enabled
async def check(update, context):
    user_id = update.effective_user.id
    if is_admin_or_vip(user_id):
        status = "♾️ UNLIMITED (VIP) 👑"
    else:
        info = user_data.get(user_id, {})
        if info.get("date") == get_today() and info.get("count", 0) >= 1:
            status = f"✅ Used: {info['count']}/1"
        else:
            status = "❌ Not used today"
    await update.message.reply_text(f"👤 {update.effective_user.first_name}\n🎯 Status: {status}")

# ═══ MAIN LIKE ═══
@check_command_enabled
async def like(update, context):
    if not is_group(update):
        return await update.message.reply_text("❌ Only works in groups!")
    
    group_id = update.effective_chat.id
    if group_id not in allowed_groups:
        return await update.message.reply_text("❌ Group not authorized!")
    
    user_id = update.effective_user.id
    is_vip = is_admin_or_vip(user_id)
    today = get_today()
    
    if not is_vip:
        reset_if_needed(group_id)
        if group_usage.get(group_id, 0) >= DAILY_LIMIT:
            return await update.message.reply_text("❌ Group limit reached!")
    
    args = context.args
    if len(args) != 2:
        return await update.message.reply_text("⚠️ Usage: /like IND 1234567890")
    
    msg = await update.message.reply_text("⏳ Sending likes from all accounts...")
    
    region = args[0].upper()
    uid = args[1]
    
    if not uid.isdigit() or len(uid) < 6:
        return await msg.edit_text("⚠️ Invalid UID!")
    
    if not is_vip:
        info = user_data.get(user_id, {})
        if info.get("date") == today and info.get("count", 0) >= 1:
            return await msg.edit_text("⛔ Already used today! Get VIP.")
    
    if not TOKEN_POOL:
        return await msg.edit_text("❌ No accounts! tokens.json mein tokens daalein.")
    
    # 24hr cooldown check
    cooldown_key = f"{uid}_{region}"
    with history_lock:
        if cooldown_key in like_history:
            elapsed = time.time() - like_history[cooldown_key]
            if elapsed < 86400:
                remaining = int(86400 - elapsed)
                return await msg.edit_text(
                    f"⚠️ Already liked! Try after {remaining//3600}h {(remaining%3600)//60}m"
                )
    
    # Send from 5 accounts
    results, likes_added = send_likes_to_garena(uid, region, count=5)
    
    if likes_added == 0:
        await msg.edit_text("⚠️ Likes fail! Tokens expire ho gaye honge.")
        return
    
    # Update counters
    if not is_vip:
        u = user_data.get(user_id, {})
        user_data[user_id] = {"date": today, "count": u.get("count", 0) + 1}
        group_usage[group_id] = group_usage.get(group_id, 0) + 1
    
    # Save cooldown
    with history_lock:
        like_history[cooldown_key] = time.time()
    
    processed_at = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    
    acc_status = "\n".join([f"  {r['acc']}: {r['status']}" for r in results])
    text = (
        f"✅ **Likes Sent!**\n\n"
        f"🎯 UID: {uid}\n"
        f"🌍 Region: {region}\n"
        f"❤️ **+{likes_added} likes**\n"
        f"👑 Accounts used: {len(results)}/{len(TOKEN_POOL)}\n\n"
        f"📋 Details:\n{acc_status}\n\n"
        f"⏱ {processed_at}"
    )
    
    if promotion_message:
        text += f"\n\n📢 {promotion_message}"
    
    await msg.edit_text(text)

@check_command_enabled
async def groupstatus(update, context):
    if not is_group(update): return
    gid = update.effective_chat.id
    reset_if_needed(gid)
    await update.message.reply_text(f"📊 Group: {group_usage.get(gid,0)}/{DAILY_LIMIT}")

@check_command_enabled
async def remain(update, context):
    today = get_today()
    c = sum(1 for uid, d in user_data.items() if d.get("date") == today and d.get("count", 0) >= 1)
    await update.message.reply_text(f"📊 Today's Users: {c}")

# ─── ADMIN ───
async def addgroup(update, context):
    if not is_admin(update.effective_user.id): return await update.message.reply_text("❌ Admin only!")
    try:
        gid = int(context.args[0]); allowed_groups.add(gid)
        await update.message.reply_text(f"✅ Group {gid} added. Total: {len(allowed_groups)}")
    except: await update.message.reply_text("Usage: /addgroup <id>")

async def removegroup(update, context):
    if not is_admin(update.effective_user.id): return await update.message.reply_text("❌ Admin only!")
    try:
        gid = int(context.args[0]); allowed_groups.discard(gid)
        await update.message.reply_text(f"✅ Group {gid} removed.")
    except: await update.message.reply_text("Usage: /removegroup <id>")

async def addvip(update, context):
    if not is_admin(update.effective_user.id): return await update.message.reply_text("❌ Admin only!")
    try:
        uid = int(context.args[0])
        if uid not in vip_users: vip_users.append(uid)
        await update.message.reply_text(f"✅ VIP {'added' if uid in vip_users else 'already VIP'}")
    except: await update.message.reply_text("Usage: /addvip <user_id>")

async def removevip(update, context):
    if not is_admin(update.effective_user.id): return await update.message.reply_text("❌ Admin only!")
    try:
        uid = int(context.args[0])
        vip_users.remove(uid) if uid in vip_users else None
        await update.message.reply_text(f"✅ VIP removed: {uid}")
    except: await update.message.reply_text("Usage: /removevip <id>")

async def setpromo(update, context):
    if not is_admin(update.effective_user.id): return await update.message.reply_text("❌ Admin only!")
    global promotion_message
    promotion_message = " ".join(context.args) if context.args else ""
    await update.message.reply_text(f"✅ Promotion: {promotion_message or 'Cleared'}")

async def enable_commands(update, context):
    if not is_admin(update.effective_user.id): return await update.message.reply_text("❌ Admin only!")
    global command_enabled; command_enabled = True
    await update.message.reply_text("✅ Commands enabled")

async def disable_commands(update, context):
    if not is_admin(update.effective_user.id): return await update.message.reply_text("❌ Admin only!")
    global command_enabled; command_enabled = False
    await update.message.reply_text("✅ Commands disabled")

async def reload_tokens(update, context):
    """Admin command to reload tokens.json without restarting bot"""
    if not is_admin(update.effective_user.id): return await update.message.reply_text("❌ Admin only!")
    global TOKEN_POOL
    try:
        with open("tokens.json", "r") as f:
            TOKEN_POOL = json.load(f)
        await update.message.reply_text(f"✅ Tokens reloaded! Now {len(TOKEN_POOL)} accounts.")
    except Exception as e:
        await update.message.reply_text(f"❌ Error: {e}")

async def error_handler(update, context):
    logger.error(f"Error: {context.error}")

# ─── MAIN ───
def main():
    app = ApplicationBuilder().token(BOT_TOKEN).build()
    
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("check", check))
    app.add_handler(CommandHandler("like", like))
    app.add_handler(CommandHandler("groupstatus", groupstatus))
    app.add_handler(CommandHandler("remain", remain))
    app.add_handler(CommandHandler("status", status_command))
    app.add_handler(CommandHandler("accounts", accounts_command))
    
    app.add_handler(CommandHandler("addgroup", addgroup))
    app.add_handler(CommandHandler("removegroup", removegroup))
    app.add_handler(CommandHandler("addvip", addvip))
    app.add_handler(CommandHandler("removevip", removevip))
    app.add_handler(CommandHandler("setpromo", setpromo))
    app.add_handler(CommandHandler("on", enable_commands))
    app.add_handler(CommandHandler("off", disable_commands))
    app.add_handler(CommandHandler("reload", reload_tokens))  # naya command
    
    app.add_error_handler(error_handler)
    
    print(f"🚀 Bot starting with {len(TOKEN_POOL)} Free Fire accounts!")
    print("📁 Tokens source: tokens.json")
    app.run_polling(allowed_updates=Update.ALL_TYPES)

if __name__ == "__main__":
    main()