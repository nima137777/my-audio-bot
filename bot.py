import asyncio
import os
import sqlite3
from datetime import datetime
from telethon import TelegramClient, events, Button
from telethon.sessions import StringSession
from rubpy.bot import Bot
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from deep_translator import GoogleTranslator
from flask import Flask
from threading import Thread

# ==========================================
# اطلاعات شما (از قبل پر شده)
# ==========================================
API_ID = 33477996
API_HASH = '384036c640dbbdae538207e521689625'
PHONE = '+989379123389'
TELEGRAM_BOT_TOKEN = '9006548885:AAFMOPNJamQFX_bCyPWj9puwxKrA2rs0o1s'
RUBIKA_TOKEN = 'DAHIAD0ZJJOBYOXLQNDLYDQQTVALMKIANRABYXTNBSZDZOOOHOAOGYDYUMCASNXS'
RUBIKA_CHAT_ID = '@storiScaryyy'
CAPTION_TEXT = "داستان ترسناک ☠️😱\n🆔 @storiScaryyy"
SESSION_STRING = "1BJwap1sBuy9Z6k41Rra2gFV3wehW2E3DD8w298P4kittHPoUzj8NFDmxO2bWKFryvkxosqKd5Kzg478FWBLg9isV_XXq6t963k1L0NZEWJpmmtviRqGrSt_6ioNy3UWFzK5zyrJSuLe7GovJcXMxL9cmlpOz4_3NTgo3V_a34yMUJtsdG6IYg9lqk_yCXMUqa-88G03wZplaCNh9pYHN8NZN58sb1gZ_GbxxXPRbyUdX47dBctAaYHU45zsf0mv7Emgd_QYzsjaC3INpHF8S7SLwElpKnf5F-GM4AscXZAsy-hSKJjhe51pD9t0NdcfJ89wCZqtvPuB_jn8wLpTIJFZk1W3p0="

# ==========================================
# وب‌سرور برای زنده نگه داشتن Render
# ==========================================
app = Flask(__name__)

@app.route('/')
def home():
    return "Bot is running successfully!"

def run_web():
    # رندر از پورت اختصاصی استفاده می‌کند
    port = int(os.environ.get("PORT", 8080))
    app.run(host='0.0.0.0', port=port)

def keep_alive():
    t = Thread(target=run_web)
    t.daemon = True
    t.start()

# ==========================================
# دیتابیس
# ==========================================
def init_db():
    conn = sqlite3.connect('bot_database.db')
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT)''')
    c.execute('''CREATE TABLE IF NOT EXISTS channels (id INTEGER PRIMARY KEY AUTOINCREMENT, channel_username TEXT UNIQUE)''')
    c.execute('''CREATE TABLE IF NOT EXISTS processed (msg_id INTEGER PRIMARY KEY, channel_username TEXT)''')
    c.execute('''CREATE TABLE IF NOT EXISTS stats (channel_username TEXT PRIMARY KEY, downloaded INTEGER, uploaded INTEGER)''')
    conn.commit()
    conn.close()

def get_setting(key, default=None):
    conn = sqlite3.connect('bot_database.db')
    c = conn.cursor()
    c.execute("SELECT value FROM settings WHERE key=?", (key,))
    row = c.fetchone()
    conn.close()
    return row[0] if row else default

def set_setting(key, value):
    conn = sqlite3.connect('bot_database.db')
    c = conn.cursor()
    c.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", (key, str(value)))
    conn.commit()
    conn.close()

init_db()

# ==========================================
# موتور پردازش
# ==========================================
async def process_channel(channel, client, rubika_bot, force_run=False):
    if channel.startswith('https://t.me/'):
        channel = channel.replace('https://t.me/', '')
    
    print(f"🔍 بررسی کانال {channel}...")
    try:
        messages = await client.get_messages(channel, limit=5)
        
        for msg in messages:
            conn = sqlite3.connect('bot_database.db')
            c = conn.cursor()
            c.execute("SELECT 1 FROM processed WHERE msg_id=?", (msg.id,))
            if c.fetchone():
                conn.close()
                continue 
            conn.close()

            file_type = None
            if msg.audio or msg.voice: file_type = 'audio'
            elif msg.video or msg.video_note: file_type = 'video'
            elif msg.document: file_type = 'document'
            elif msg.photo: file_type = 'photo'
            elif msg.text and not msg.media: file_type = 'text'

            if file_type and get_setting(f"send_{file_type}", "1") == "1":
                print(f"✅ پیدا شد ({file_type}) در {channel}. در حال پردازش...")
                
                original_text = msg.text if msg.text else ""
                translated_text = original_text
                if original_text and get_setting("auto_translate", "0") == "1":
                    try:
                        translated_text = GoogleTranslator(source='auto', target='fa').translate(original_text)
                    except:
                        pass

                if file_type == 'text':
                    try:
                        rubika_bot.send_message(RUBIKA_CHAT_ID, translated_text)
                        await client.send_message('me', translated_text)
                        save_stat(channel, 'uploaded')
                    except Exception as e: print(f"خطا متن: {e}")
                else:
                    file_path = await client.download_media(msg, './')
                    if file_path:
                        caption_to_send = CAPTION_TEXT
                        if translated_text and get_setting("auto_translate", "0") == "1":
                            caption_to_send += f"\n\n📝 {translated_text[:100]}..."
                            
                        try:
                            rubika_bot.send_file(RUBIKA_CHAT_ID, file_path, caption=caption_to_send)
                            await client.send_file('me', file_path, caption=caption_to_send)
                            save_stat(channel, 'uploaded')
                            print(f"🎉 آپلود شد: {os.path.basename(file_path)}")
                        except Exception as e:
                            print(f"❌ خطا در روبیکا: {e}")
                        
                        if os.path.exists(file_path): os.remove(file_path)
                
                save_stat(channel, 'downloaded')
                conn = sqlite3.connect('bot_database.db')
                c = conn.cursor()
                c.execute("INSERT OR IGNORE INTO processed (msg_id, channel_username) VALUES (?, ?)", (msg.id, channel))
                conn.commit()
                conn.close()
                break 
                
    except Exception as e:
        print(f"❌ خطا در خواندن کانال {channel}: {e}")

def save_stat(channel, stat_type):
    conn = sqlite3.connect('bot_database.db')
    c = conn.cursor()
    c.execute("INSERT OR IGNORE INTO stats (channel_username, downloaded, uploaded) VALUES (?, 0, 0)", (channel,))
    c.execute(f"UPDATE stats SET {stat_type} = {stat_type} + 1 WHERE channel_username=?", (channel,))
    conn.commit()
    conn.close()

async def process_all(client, rubika_bot, force_run=False):
    conn = sqlite3.connect('bot_database.db')
    c = conn.cursor()
    c.execute("SELECT channel_username FROM channels")
    channels = [row[0] for row in c.fetchall()]
    conn.close()
    
    print(f"\n🚀 شروع پردازش همزمان {len(channels)} کانال...")
    tasks = [process_channel(ch, client, rubika_bot, force_run) for ch in channels]
    await asyncio.gather(*tasks)

# ==========================================
# رابط کاربری
# ==========================================
LANG = {
    'fa': {
        'welcome': "سلام رئیس! 👋\nبه ربات خفن مولتی‌کانال خوش آمدید.",
        'btn_report': "📊 گزارش تفکیکی",
        'btn_add_channel': "➕ افزودن کانال",
        'btn_formats': "⚙️ تنظیم فرمت‌ها",
        'btn_run': "🚀 اجرای فوری",
        'btn_lang': "🌐 تغییر زبان (English)",
        'btn_help': "📚 راهنمای ربات",
        'back': "🔙 بازگشت"
    },
    'en': {
        'welcome': "Hello Boss! 👋\nWelcome to the awesome Multi-Channel Bot.",
        'btn_report': "📊 Detailed Report",
        'btn_add_channel': "➕ Add Channel",
        'btn_formats': "⚙️ Formats Settings",
        'btn_run': "🚀 Force Run Now",
        'btn_lang': "🌐 Change Language (فارسی)",
        'btn_help': "📚 Bot Guide",
        'back': "🔙 Back"
    }
}

async def main():
    # 1. اتصال به تلگرام (با سشن)
    client = TelegramClient(StringSession(SESSION_STRING), API_ID, API_HASH)
    await client.start()
    
    # 2. اتصال به ربات تلگرام
    bot_client = TelegramClient('bot_session', API_ID, API_HASH)
    await bot_client.start(bot_token=TELEGRAM_BOT_TOKEN)
    
    # 3. اتصال به روبیکا
    rubika_bot = Bot(RUBIKA_TOKEN)
    
    me = await bot_client.get_me()
    if not get_setting('owner_id'):
        set_setting('owner_id', me.id)

    def get_main_menu(lang):
        return [
            [Button.inline(LANG[lang]['btn_run'], b"force_run")],
            [Button.inline(LANG[lang]['btn_report'], b"report"), Button.inline(LANG[lang]['btn_formats'], b"formats")],
            [Button.inline(LANG[lang]['btn_add_channel'], b"add_channel"), Button.inline(LANG[lang]['btn_help'], b"help")],
            [Button.inline(LANG[lang]['btn_lang'], b"toggle_lang")]
        ]

    @bot_client.on(events.NewMessage(pattern='/start'))
    async def start_handler(event):
        if event.sender_id != int(get_setting('owner_id')): return
        lang = get_setting('lang', 'fa')
        await event.respond(LANG[lang]['welcome'], buttons=get_main_menu(lang))

    @bot_client.on(events.CallbackQuery)
    async def callback_handler(event):
        if event.sender_id != int(get_setting('owner_id')): return
        data = event.data.decode('utf-8')
        lang = get_setting('lang', 'fa')

        if data == 'force_run':
            await event.answer("🚀 شروع شد! در حال بررسی کانال‌ها...", alert=True)
            asyncio.create_task(process_all(client, rubika_bot, force_run=True))
            
        elif data == 'toggle_lang':
            new_lang = 'en' if lang == 'fa' else 'fa'
            set_setting('lang', new_lang)
            await event.edit(LANG[new_lang]['welcome'], buttons=get_main_menu(new_lang))

        elif data == 'report':
            conn = sqlite3.connect('bot_database.db')
            c = conn.cursor()
            c.execute("SELECT * FROM stats")
            rows = c.fetchall()
            conn.close()
            msg = "📊 **گزارش:**\n\n" if lang == 'fa' else "📊 **Report:**\n\n"
            if not rows: msg += "داده‌ای نیست." if lang == 'fa' else "No data."
            for row in rows:
                msg += f"📌 **{row[0]}**\n📥 DL: {row[1]} | 📤 UP: {row[2]}\n\n"
            await event.edit(msg, buttons=[[Button.inline(LANG[lang]['back'], b"back")]], parse_mode='md')

        elif data == 'formats':
            msg = "تنظیمات (برای تغییر کلیک کنید):" if lang == 'fa' else "Settings (Click to toggle):"
            btns = []
            for fmt in ['audio', 'video', 'photo', 'document', 'text']:
                status = "✅" if get_setting(f"send_{fmt}", "1") == "1" else "❌"
                btns.append([Button.inline(f"{fmt.upper()} : {status}", f"toggle_{fmt}".encode('utf-8'))])
            
            trans_status = "✅" if get_setting("auto_translate", "0") == "1" else "❌"
            trans_text = "مترجم خودکار (فارسی)" if lang == 'fa' else "Auto Translator (FA)"
            btns.append([Button.inline(f"{trans_text} : {trans_status}", b"toggle_translate")])
            
            btns.append([Button.inline(LANG[lang]['back'], b"back")])
            await event.edit(msg, buttons=btns)

        elif data.startswith('toggle_'):
            fmt = data.split('_')[1]
            if fmt == 'translate':
                current = get_setting("auto_translate", "0")
                set_setting("auto_translate", "1" if current == "0" else "0")
            else:
                current = get_setting(f"send_{fmt}", "1")
                set_setting(f"send_{fmt}", "0" if current == "1" else "1")
            await callback_handler(event)

        elif data == 'add_channel':
            await event.edit("آیدی کانال را بفرستید (بدون @):" if lang == 'fa' else "Send channel ID (without @):")
            @bot_client.on(events.NewMessage())
            async def channel_handler(e):
                ch = e.text.replace('https://t.me/', '').replace('@', '').strip()
                conn = sqlite3.connect('bot_database.db')
                c = conn.cursor()
                try:
                    c.execute("INSERT INTO channels (channel_username) VALUES (?)", (ch,))
                    conn.commit()
                    await e.respond(f"✅ کانال `{ch}` اضافه شد." if lang == 'fa' else f"✅ Channel `{ch}` added.")
                except:
                    await e.respond("تکراری است." if lang == 'fa' else "Already exists.")
                conn.close()
                bot_client.remove_event_handler(channel_handler)
                await e.respond(LANG[lang]['welcome'], buttons=get_main_menu(lang))

        elif data == 'help':
            guide = """📚 **راهنمای ربات (نسخه ۳.۰)**

🚀 **اجرای فوری:** اگر نمی‌خواهی تا صبح صبر کنی، این دکمه را بزن تا همین الان کانال‌ها چک شوند.
📊 **گزارش:** تعداد دانلود و آپلود هر کانال را نشان می‌دهد.
⚙️ **تنظیم فرمت‌ها:** تعیین کن ربات چه چیزهایی (ویس، عکس، ویدیو، متن) را کپی کند. همچنین می‌توانی «مترجم خودکار» را روشن کنی تا متون انگلیسی به فارسی ترجمه شوند.
➕ **افزودن کانال:** هر تعداد کانال تلگرام که می‌خواهی را اضافه کن.
💾 **بکاپ:** ربات به صورت خودکار همه فایل‌ها را در Saved Messages تلگرامت هم ذخیره می‌کند."""
            await event.edit(guide, buttons=[[Button.inline(LANG[lang]['back'], b"back")]])

        elif data == 'back':
            await event.edit(LANG[lang]['welcome'], buttons=get_main_menu(lang))

    scheduler = AsyncIOScheduler()
    def job():
        now = datetime.now()
        if 3 <= now.hour < 7:
            asyncio.create_task(process_all(client, rubika_bot))
    scheduler.add_job(job, 'interval', minutes=30)
    scheduler.start()

    print("🤖 ربات خفن روشن شد.")
    await bot_client.run_until_disconnected()

if __name__ == '__main__':
    keep_alive() # روشن کردن وب‌سرور برای رندر
    asyncio.run(main())
