import telebot
from telebot import types
import sqlite3
from contextlib import closing
import logging
import re
import time
import requests

# Botuň sazlamalary
BOT_TOKEN = '8238956091:AAEMoVHZcGiLLFGoEeNaoffccH3jLxwJPdU'
ADMIN_IDS = [7194433458]

bot = telebot.TeleBot(BOT_TOKEN)

# Loglamagy sazlamak
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    filename='bot.log'
)

# Maglumatlar bazasyny başlatmak
def init_db():
    with closing(sqlite3.connect('suliksponsor.db', check_same_thread=False)) as conn:
        with conn:
            # Ulanyjylar tablisasy
            conn.execute('''CREATE TABLE IF NOT EXISTS users (
                                user_id INTEGER PRIMARY KEY,
                                username TEXT,
                                first_name TEXT,
                                last_name TEXT,
                                joined_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                            )''')
            # Sponsorlar tablisasy
            conn.execute('''CREATE TABLE IF NOT EXISTS sponsors (
                                id INTEGER PRIMARY KEY AUTOINCREMENT,
                                channel_id TEXT UNIQUE,
                                link TEXT,
                                position INTEGER,
                                added_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                            )''')
            # Sazlamalar tablisasy
            conn.execute('''CREATE TABLE IF NOT EXISTS settings (
                                key TEXT PRIMARY KEY,
                                value TEXT
                            )''')
            # Addlistler tablisasy
            conn.execute('''CREATE TABLE IF NOT EXISTS addlists (
                                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                                    name TEXT,
                                    link TEXT UNIQUE,
                                    position INTEGER,
                                    added_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                                )''')

            # Sazlamalar üçin açarlar
            conn.execute("INSERT OR IGNORE INTO settings (key, value) VALUES ('start_text', 'Salam! VPN almak üçin aşakdaky kanallara agza boluň we Agza boldym ✅ düwmesine basin.')")
            conn.execute("INSERT OR IGNORE INTO settings (key, value) VALUES ('vpn_code', 'VPN123456')")
            conn.execute("INSERT OR IGNORE INTO settings (key, value) VALUES ('welcome_message', 'Salam! Boty işletmek üçin /start buýrugyny ulanyň.')")

init_db()

# Kömekçi funksiýalar
def get_setting(key):
    with closing(sqlite3.connect('suliksponsor.db', check_same_thread=False)) as conn:
        try:
            cur = conn.execute("SELECT value FROM settings WHERE key = ?", (key,))
            res = cur.fetchone()
            return res[0] if res else ''
        except Exception as e:
            logging.error(f"Sazlama almak ýalňyşlygy (key={key}): {str(e)}")
            return ''

def set_setting(key, value):
    with closing(sqlite3.connect('suliksponsor.db', check_same_thread=False)) as conn:
        try:
            with conn:
                conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", (key, value))
        except Exception as e:
            logging.error(f"Sazlama goýmak ýalňyşlygy (key={key}): {str(e)}")

def get_sponsors():
    with closing(sqlite3.connect('suliksponsor.db', check_same_thread=False)) as conn:
        try:
            cur = conn.execute("SELECT id, channel_id, link, position FROM sponsors ORDER BY position ASC")
            return cur.fetchall()
        except Exception as e:
            logging.error(f"Sponsorlary almak ýalňyşlygy: {str(e)}")
            return []

def get_addlists():
    with closing(sqlite3.connect('suliksponsor.db', check_same_thread=False)) as conn:
        try:
            cur = conn.execute("SELECT id, name, link, position FROM addlists ORDER BY position ASC")
            return cur.fetchall()
        except Exception as e:
            logging.error(f"Addlistleri almak ýalňyşlygy: {str(e)}")
            return []

def is_user_subscribed(user_id, channel_id):
    try:
        member = bot.get_chat_member(channel_id, user_id)
        return member.status in ['member', 'administrator', 'creator']
    except Exception as e:
        logging.error(f"Kanal agzalygyny barlamak ýalňyşlygy (channel_id={channel_id}, user_id={user_id}): {str(e)}")
        return False

def get_channel_name(channel_id=None, link=None):
    try:
        if channel_id:
            chat = bot.get_chat(channel_id)
            return chat.title or f"Kanal {channel_id}"
        elif link and link.startswith('https://t.me/'):
            username = link.replace('https://t.me/', '@')
            chat = bot.get_chat(username)
            return chat.title or username
        else:
            return link.split('/')[-1] if link else "Bilinmeýän Kanal"
    except Exception as e:
        logging.error(f"Kanal adyny almakda ýalňyşlyk: {str(e)}")
        return link.split('/')[-1] if link else "Bilinmeýän Kanal"

def get_channel_id_from_link(link):
    try:
        if link.startswith('https://t.me/'):
            username = link.replace('https://t.me/', '@')
            chat = bot.get_chat(username)
            return str(chat.id)
        return None
    except Exception as e:
        logging.error(f"Kanal ID almak ýalňyşlygy: {str(e)}")
        return None

def update_channel_position(channel_type, channel_id, new_position):
    with closing(sqlite3.connect('suliksponsor.db', check_same_thread=False)) as conn:
        try:
            with conn:
                if channel_type == 'sponsor':
                    sponsors = get_sponsors()
                    max_position = len(sponsors)
                    
                    if new_position < 1 or new_position > max_position:
                        return False, f"Ýalňyş pozisiýa! 1-den {max_position}-e çenli san iberiň."
                    
                    current_pos = None
                    for sponsor in sponsors:
                        if sponsor[0] == channel_id:
                            current_pos = sponsor[3]
                            break
                    
                    if current_pos is None:
                        return False, "Sponsor tapylmady!"
                    
                    if new_position > current_pos:
                        conn.execute('''UPDATE sponsors SET position = position - 1 
                                      WHERE position > ? AND position <= ?''', 
                                   (current_pos, new_position))
                    elif new_position < current_pos:
                        conn.execute('''UPDATE sponsors SET position = position + 1 
                                      WHERE position >= ? AND position < ?''', 
                                   (new_position, current_pos))
                    
                    conn.execute("UPDATE sponsors SET position = ? WHERE id = ?", 
                               (new_position, channel_id))
                    
                elif channel_type == 'addlist':
                    addlists = get_addlists()
                    max_position = len(addlists)
                    
                    if new_position < 1 or new_position > max_position:
                        return False, f"Ýalňyş pozisiýa! 1-den {max_position}-e çenli san iberiň."
                    
                    current_pos = None
                    for addlist in addlists:
                        if addlist[0] == channel_id:
                            current_pos = addlist[3]
                            break
                    
                    if current_pos is None:
                        return False, "Addlist tapylmady!"
                    
                    if new_position > current_pos:
                        conn.execute('''UPDATE addlists SET position = position - 1 
                                      WHERE position > ? AND position <= ?''', 
                                   (current_pos, new_position))
                    elif new_position < current_pos:
                        conn.execute('''UPDATE addlists SET position = position + 1 
                                      WHERE position >= ? AND position < ?''', 
                                   (new_position, current_pos))
                    
                    conn.execute("UPDATE addlists SET position = ? WHERE id = ?", 
                               (new_position, channel_id))
                
                return True, f"Üstünlikli üýtgedildi! Täze pozisiýa: #{new_position}"
                
        except Exception as e:
            logging.error(f"Pozisiýa üýtgetmek ýalňyşlygy: {str(e)}")
            return False, f"Pozisiýa üýtgetmekde ýalňyşlyk: {str(e)}"

def update_user_info(user_id, username, first_name, last_name):
    with closing(sqlite3.connect('suliksponsor.db', check_same_thread=False)) as conn:
        try:
            with conn:
                conn.execute('''INSERT OR REPLACE INTO users 
                              (user_id, username, first_name, last_name) 
                              VALUES (?, ?, ?, ?)''',
                          (user_id, username, first_name, last_name))
        except Exception as e:
            logging.error(f"Ulanyjy maglumatlaryny täzelemekde ýalňyşlyk: {str(e)}")

# /start buýrugy
@bot.message_handler(commands=['start'])
def start_handler(message):
    user_id = message.from_user.id
    chat_id = message.chat.id
    
    update_user_info(
        user_id,
        message.from_user.username,
        message.from_user.first_name,
        message.from_user.last_name
    )
    
    start_text = get_setting('start_text').strip()
    if not start_text:
        start_text = "Salam! VPN almak üçin aşakdaky kanallara agza boluň we Agza boldym ✅ düwmesine basin."

    sponsors = get_sponsors()
    addlists = get_addlists()
    
    if not sponsors and not addlists:
        bot.send_message(chat_id, "📭 Kanal ýa-da Addlist tapylmady. Admin bilen habarlaşyň.")
        return

    markup = types.InlineKeyboardMarkup(row_width=2)
    buttons = []
    
    for i, sponsor in enumerate(sponsors, 1):
        channel_name = get_channel_name(channel_id=sponsor[1])
        button_text = f"📢 Kanal {i}"
        buttons.append(types.InlineKeyboardButton(button_text, url=sponsor[2]))
    
    for i, addlist in enumerate(addlists, len(sponsors) + 1):
        button_text = f"🔗 {addlist[1]}"
        buttons.append(types.InlineKeyboardButton(button_text, url=addlist[2]))
    
    for i in range(0, len(buttons), 2):
        if i + 1 < len(buttons):
            markup.row(buttons[i], buttons[i + 1])
        else:
            markup.row(buttons[i])
    
    markup.add(types.InlineKeyboardButton("✅ Agza boldym", callback_data="check_sub"))
    
    try:
        bot.send_message(chat_id, start_text, reply_markup=markup, parse_mode='HTML')
    except Exception as e:
        logging.error(f"Start habary ibermekde ýalňyşlyk: {str(e)}")
        bot.send_message(chat_id, start_text, reply_markup=markup)

# Agzalygy barlamak üçin callback
@bot.callback_query_handler(func=lambda call: call.data == "check_sub")
def check_sub_callback(call):
    user_id = call.from_user.id
    chat_id = call.message.chat.id
    logging.info(f"Check_sub callback alındy, ulanyjy ID: {user_id}")

    sponsors = get_sponsors()
    not_subscribed_channels = []

    for sponsor in sponsors:
        channel_id = sponsor[1]
        if not is_user_subscribed(user_id, channel_id):
            channel_name = get_channel_name(channel_id=channel_id)
            not_subscribed_channels.append(f"• {channel_name} - {sponsor[2]}")

    if not_subscribed_channels:
        text = "❌ Siz aşakdaky kanallara agza bolmadyk:\n\n" + "\n".join(not_subscribed_channels)
        bot.answer_callback_query(call.id, text=text[:200], show_alert=True)
    else:
        bot.answer_callback_query(call.id, text="✅ Siz ähli kanallara agza bolduňyz! VPN kody iberilýär...", show_alert=False)
        vpn_code = get_setting('vpn_code')
        if vpn_code:
            try:
                bot.send_message(chat_id, f"🎉 Gratulýasiýa! VPN kodyňyz:\n\n<code>{vpn_code}</code>", parse_mode='HTML')
            except:
                bot.send_message(chat_id, f"🎉 Gratulýasiýa! VPN kodyňyz:\n\n{vpn_code}")
        else:
            bot.send_message(chat_id, "⚠️ VPN kody heniz sazlanmady. Admin bilen habarlaşyň.")

# Admin paneli
@bot.message_handler(commands=['admin'])
def admin_panel(message):
    if message.from_user.id not in ADMIN_IDS:
        bot.send_message(message.chat.id, "⛔ Siz admin däl!")
        logging.warning(f"Admin paneline rugsatsyz girmek synanyşygy: {message.from_user.id}")
        return
    
    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.add(
        types.InlineKeyboardButton("➕ Sponsor goş", callback_data="add_sponsor"),
        types.InlineKeyboardButton("➖ Sponsor aýyr", callback_data="remove_sponsor"),
        types.InlineKeyboardButton("✏️ Start tekst üýtget", callback_data="edit_start"),
        types.InlineKeyboardButton("🔐 VPN kod üýtget", callback_data="edit_code"),
        types.InlineKeyboardButton("🔄 Sponsor ýerini üýtget", callback_data="change_sponsor_position"),
        types.InlineKeyboardButton("🔄 Addlist ýerini üýtget", callback_data="change_addlist_position"),
        types.InlineKeyboardButton("➕ Addlist goş", callback_data="add_addlist"),
        types.InlineKeyboardButton("➖ Addlist aýyr", callback_data="remove_addlist"),
        types.InlineKeyboardButton("📢 Rassylka", callback_data="broadcast"),
        types.InlineKeyboardButton("📢 KANALLARA POST", callback_data="channel_post"),
        types.InlineKeyboardButton("📊 Statistika", callback_data="stats")
    )
    bot.send_message(message.chat.id, "👮‍♂️ Admin paneline hoş geldiňiz!", reply_markup=markup)
    logging.info(f"Admin paneli açyldy: {message.from_user.id}")

# Admin callback işleyjisi
admin_states = {}

@bot.callback_query_handler(func=lambda call: call.from_user.id in ADMIN_IDS)
def admin_callbacks(call):
    data = call.data
    user_id = call.from_user.id
    logging.info(f"Admin callback alındy: {data}, ulanyjy ID: {user_id}")

    if data == "add_sponsor":
        admin_states[user_id] = {"action": "adding_sponsor"}
        bot.send_message(user_id, "📢 Sponsor kanalyň linkini iberiň:\n\nMysal: https://t.me/kanal")
        bot.answer_callback_query(call.id)

    elif data == "remove_sponsor":
        sponsors = get_sponsors()
        if not sponsors:
            bot.send_message(user_id, "📭 Sponsor kanallary tapylmady.")
            bot.answer_callback_query(call.id)
            return
        
        markup = types.InlineKeyboardMarkup()
        for sponsor in sponsors:
            channel_name = get_channel_name(channel_id=sponsor[1])
            btn = types.InlineKeyboardButton(
                f"📢 {channel_name} (Poz: {sponsor[3]})", 
                callback_data=f"del_sponsor_{sponsor[0]}"
            )
            markup.add(btn)
        
        markup.add(types.InlineKeyboardButton("🔙 Yza", callback_data="admin_back"))
        bot.send_message(user_id, "🗑 Aýyrmak isleýän sponsor kanalyňyzy saýlaň:", reply_markup=markup)
        bot.answer_callback_query(call.id)

    elif data == "edit_start":
        current_text = get_setting('start_text')
        admin_states[user_id] = {"action": "edit_start_text"}
        bot.send_message(user_id, f"✏️ Täze start tekstini iberiň:\n\nHäzirki tekst:\n{current_text}")
        bot.answer_callback_query(call.id)

    elif data == "edit_code":
        current_code = get_setting('vpn_code')
        admin_states[user_id] = {"action": "edit_vpn_code"}
        bot.send_message(user_id, f"🔐 Täze VPN kodyny iberiň:\n\nHäzirki kod: {current_code}")
        bot.answer_callback_query(call.id)

    elif data == "change_sponsor_position":
        sponsors = get_sponsors()
        if not sponsors:
            bot.send_message(user_id, "📭 Sponsor kanallary tapylmady.")
            bot.answer_callback_query(call.id)
            return
        
        markup = types.InlineKeyboardMarkup()
        for sponsor in sponsors:
            channel_name = get_channel_name(channel_id=sponsor[1])
            btn = types.InlineKeyboardButton(
                f"📢 {channel_name} (Poz: {sponsor[3]})", 
                callback_data=f"select_sponsor_pos_{sponsor[0]}"
            )
            markup.add(btn)
        
        markup.add(types.InlineKeyboardButton("🔙 Yza", callback_data="admin_back"))
        bot.send_message(user_id, "🔄 Ýerini üýtgetmek isleýän sponsor kanaly saýlaň:", reply_markup=markup)
        bot.answer_callback_query(call.id)

    elif data == "add_addlist":
        admin_states[user_id] = {"action": "adding_addlist"}
        bot.send_message(user_id, "🔗 Addlist adyny we linkini iberiň:\n\nMysal:\nAddlist ady\nhttps://t.me/kanal")
        bot.answer_callback_query(call.id)

    elif data == "remove_addlist":
        addlists = get_addlists()
        if not addlists:
            bot.send_message(user_id, "📭 Addlist tapylmady.")
            bot.answer_callback_query(call.id)
            return
        
        markup = types.InlineKeyboardMarkup()
        for addlist in addlists:
            btn = types.InlineKeyboardButton(
                f"🔗 {addlist[1]} (Poz: {addlist[3]})", 
                callback_data=f"del_addlist_{addlist[0]}"
            )
            markup.add(btn)
        
        markup.add(types.InlineKeyboardButton("🔙 Yza", callback_data="admin_back"))
        bot.send_message(user_id, "🗑 Aýyrmak isleýän addlisti saýlaň:", reply_markup=markup)
        bot.answer_callback_query(call.id)

    elif data == "change_addlist_position":
        addlists = get_addlists()
        if not addlists:
            bot.send_message(user_id, "📭 Addlist tapylmady.")
            bot.answer_callback_query(call.id)
            return
        
        markup = types.InlineKeyboardMarkup()
        for addlist in addlists:
            btn = types.InlineKeyboardButton(
                f"🔗 {addlist[1]} (Poz: {addlist[3]})", 
                callback_data=f"select_addlist_pos_{addlist[0]}"
            )
            markup.add(btn)
        
        markup.add(types.InlineKeyboardButton("🔙 Yza", callback_data="admin_back"))
        bot.send_message(user_id, "🔄 Ýerini üýtgetmek isleýän addlisti saýlaň:", reply_markup=markup)
        bot.answer_callback_query(call.id)

    elif data == "broadcast":
        admin_states[user_id] = {"action": "broadcast_text"}
        bot.send_message(user_id, "📢 Rassylka üçin tekst ýa-da habar iberiň:")
        bot.answer_callback_query(call.id)

    elif data == "channel_post":
        admin_states[user_id] = {
            "action": "channel_post_content",
            "data": {
                "text": "",
                "photo": None,
                "video": None,
                "document": None,
                "buttons": []
            }
        }
        bot.send_message(user_id, 
            "📢 **KANALLARA POST ÝOLLA**\n\n"
            "Post üçin mazmuny iberiň:\n"
            "• Tekst\n"
            "• Surat (tekst bilen ýa-da tek)\n"
            "• Wideo\n"
            "• Dokument\n\n"
            "Ýa-da 'Ýatyr' diýip ýazyň.", 
            parse_mode='Markdown')
        bot.answer_callback_query(call.id)

    elif data == "stats":
        with closing(sqlite3.connect('suliksponsor.db', check_same_thread=False)) as conn:
            try:
                cur = conn.cursor()
                cur.execute("SELECT COUNT(*) FROM users")
                users_count = cur.fetchone()[0]
                
                cur.execute("SELECT COUNT(*) FROM sponsors")
                sponsors_count = cur.fetchone()[0]
                
                cur.execute("SELECT COUNT(*) FROM addlists")
                addlists_count = cur.fetchone()[0]
                
                cur.execute("SELECT COUNT(DISTINCT user_id) FROM users WHERE joined_date >= datetime('now', '-1 day')")
                daily_users = cur.fetchone()[0]
                
                stats_text = f"""📊 **Bot Statistikasy:**

👥 **Jemi ulanyjylar:** {users_count}
📈 **Soňky 24 sagatdaky ulanyjylar:** {daily_users}
📢 **Sponsor kanallar:** {sponsors_count}
🔗 **Addlistler:** {addlists_count}
👮 **Adminlar:** {len(ADMIN_IDS)}

⏰ **Server wagty:** {time.strftime('%Y-%m-%d %H:%M:%S')}"""
                
                bot.send_message(user_id, stats_text, parse_mode='Markdown')
                bot.answer_callback_query(call.id)
            except Exception as e:
                logging.error(f"Statistika ýalňyşlygy: {str(e)}")
                bot.send_message(user_id, f"❌ Statistika almakda ýalňyşlyk: {str(e)}")
                bot.answer_callback_query(call.id)

    elif data == "admin_back":
        admin_panel(call.message)
        bot.answer_callback_query(call.id)

    elif data.startswith("del_sponsor_"):
        sponsor_id = int(data.split("_")[-1])
        with closing(sqlite3.connect('suliksponsor.db', check_same_thread=False)) as conn:
            try:
                with conn:
                    cur = conn.execute("SELECT channel_id, link FROM sponsors WHERE id = ?", (sponsor_id,))
                    sponsor = cur.fetchone()
                    
                    if sponsor:
                        conn.execute("DELETE FROM sponsors WHERE id = ?", (sponsor_id,))
                        sponsors = get_sponsors()
                        for i, sp in enumerate(sponsors, 1):
                            conn.execute("UPDATE sponsors SET position = ? WHERE id = ?", (i, sp[0]))
                        
                        channel_name = get_channel_name(channel_id=sponsor[0])
                        bot.answer_callback_query(call.id, f"✅ Sponsor '{channel_name}' üstünlikli aýryldy.")
                        bot.delete_message(user_id, call.message.message_id)
                        admin_panel(call.message)
                    else:
                        bot.answer_callback_query(call.id, "❌ Sponsor tapylmady.")
                        
            except Exception as e:
                logging.error(f"Sponsor pozmak ýalňyşlygy: {str(e)}")
                bot.answer_callback_query(call.id, f"❌ Sponsor pozmakda ýalňyşlyk: {str(e)}")

    elif data.startswith("del_addlist_"):
        addlist_id = int(data.split("_")[-1])
        with closing(sqlite3.connect('suliksponsor.db', check_same_thread=False)) as conn:
            try:
                with conn:
                    cur = conn.execute("SELECT name FROM addlists WHERE id = ?", (addlist_id,))
                    addlist = cur.fetchone()
                    
                    if addlist:
                        conn.execute("DELETE FROM addlists WHERE id = ?", (addlist_id,))
                        addlists = get_addlists()
                        for i, al in enumerate(addlists, 1):
                            conn.execute("UPDATE addlists SET position = ? WHERE id = ?", (i, al[0]))
                        
                        bot.answer_callback_query(call.id, f"✅ Addlist '{addlist[0]}' üstünlikli aýryldy.")
                        bot.delete_message(user_id, call.message.message_id)
                        admin_panel(call.message)
                    else:
                        bot.answer_callback_query(call.id, "❌ Addlist tapylmady.")
                        
            except Exception as e:
                logging.error(f"Addlist pozmak ýalňyşlygy: {str(e)}")
                bot.answer_callback_query(call.id, f"❌ Addlist pozmakda ýalňyşlyk: {str(e)}")

    elif data.startswith("select_sponsor_pos_"):
        sponsor_id = int(data.split("_")[-1])
        admin_states[user_id] = {"action": "set_sponsor_position", "sponsor_id": sponsor_id}
        
        sponsors = get_sponsors()
        current_pos = None
        for sponsor in sponsors:
            if sponsor[0] == sponsor_id:
                current_pos = sponsor[3]
                break
        
        if current_pos:
            bot.send_message(user_id, f"🔄 Sponsor üçin täze pozisiýany iberiň (1-{len(sponsors)}):\n\nHäzirki pozisiýa: {current_pos}")
        else:
            bot.send_message(user_id, f"🔄 Sponsor üçin täze pozisiýany iberiň (1-{len(sponsors)}):")
        
        bot.answer_callback_query(call.id)

    elif data.startswith("select_addlist_pos_"):
        addlist_id = int(data.split("_")[-1])
        admin_states[user_id] = {"action": "set_addlist_position", "addlist_id": addlist_id}
        
        addlists = get_addlists()
        current_pos = None
        for addlist in addlists:
            if addlist[0] == addlist_id:
                current_pos = addlist[3]
                break
        
        if current_pos:
            bot.send_message(user_id, f"🔄 Addlist üçin täze pozisiýany iberiň (1-{len(addlists)}):\n\nHäzirki pozisiýa: {current_pos}")
        else:
            bot.send_message(user_id, f"🔄 Addlist üçin täze pozisiýany iberiň (1-{len(addlists)}):")
        
        bot.answer_callback_query(call.id)

    # ÝATYR we ÝOLLA düwmeleri üçin işleýji
    elif data == "confirm_post_send":
        # Posty kanallara ibermek
        user_id = call.from_user.id
        if user_id in admin_states and "post_data" in admin_states[user_id]:
            post_data = admin_states[user_id]["post_data"]
            
            sponsors = get_sponsors()
            total_channels = len(sponsors)
            success_count = 0
            fail_count = 0
            
            bot.edit_message_text(
                f"📢 Post {total_channels} kanala iberilýär...\n\n⏳ Garaşyň...",
                user_id,
                call.message.message_id
            )
            
            for sponsor in sponsors:
                try:
                    channel_id = sponsor[1]
                    
                    if post_data["photo"]:
                        if post_data["text"]:
                            bot.send_photo(channel_id, post_data["photo"], 
                                         caption=post_data["text"], 
                                         reply_markup=post_data["markup"], 
                                         parse_mode='HTML')
                        else:
                            bot.send_photo(channel_id, post_data["photo"], 
                                         reply_markup=post_data["markup"])
                    
                    elif post_data["video"]:
                        if post_data["text"]:
                            bot.send_video(channel_id, post_data["video"], 
                                         caption=post_data["text"], 
                                         reply_markup=post_data["markup"], 
                                         parse_mode='HTML')
                        else:
                            bot.send_video(channel_id, post_data["video"], 
                                         reply_markup=post_data["markup"])
                    
                    elif post_data["document"]:
                        if post_data["text"]:
                            bot.send_document(channel_id, post_data["document"], 
                                            caption=post_data["text"], 
                                            reply_markup=post_data["markup"], 
                                            parse_mode='HTML')
                        else:
                            bot.send_document(channel_id, post_data["document"], 
                                            reply_markup=post_data["markup"])
                    
                    else:
                        bot.send_message(channel_id, post_data["text"], 
                                       reply_markup=post_data["markup"], 
                                       parse_mode='HTML')
                    
                    success_count += 1
                    time.sleep(1)
                    
                except Exception as e:
                    fail_count += 1
                    channel_name = get_channel_name(channel_id=sponsor[1])
                    logging.error(f"Kanal post ýalňyşlygy {channel_name}: {str(e)}")
            
            result_text = f"""✅ **KANALLARA POST TAMAMLANDY**

📢 **Jemi kanallar:** {total_channels}
✅ **Üstünlikli iberilen:** {success_count}
❌ **Iberilmedik:** {fail_count}
📊 **Üstünlik:** {round((success_count/total_channels)*100, 2)}%"""
            
            bot.edit_message_text(result_text, user_id, call.message.message_id, parse_mode='Markdown')
            
            # Post maglumatlaryny poz
            if user_id in admin_states:
                admin_states.pop(user_id)
                
        else:
            bot.answer_callback_query(call.id, "❌ Post maglumatlary tapylmady!")
            
    elif data == "confirm_post_cancel":
        user_id = call.from_user.id
        bot.edit_message_text(
            "❌ Post iberilmegi ýatyruldy.",
            user_id,
            call.message.message_id
        )
        if user_id in admin_states:
            admin_states.pop(user_id)

# Admin habar işleyjisi
@bot.message_handler(content_types=['text', 'photo', 'video', 'document'], func=lambda m: m.from_user.id in ADMIN_IDS)
def admin_message_handler(message):
    user_id = message.from_user.id
    if user_id not in admin_states:
        return

    state = admin_states[user_id]
    logging.info(f"Admin habar alındy: {message.text if message.text else 'Media'}, action: {state['action']}")

    if state["action"] == "adding_sponsor":
        text = message.text.strip()
        try:
            if not text.startswith('https://t.me/'):
                bot.send_message(user_id, "❌ Ýalňyş link. Link 'https://t.me/' bilen başlamaly!\n\nMysal: https://t.me/kanal")
                return
            
            channel_id = get_channel_id_from_link(text)
            if not channel_id:
                bot.send_message(user_id, "❌ Kanal ID alynmady! Linkiň dogrudygyny barlaň we botyň kanala admin edilendigine göz ýetiriň.")
                return
            
            try:
                chat = bot.get_chat(channel_id)
                if chat.type not in ['channel', 'supergroup']:
                    bot.send_message(user_id, "❌ Bu kanal ýa-da supergroup däl!")
                    return
            except Exception as e:
                bot.send_message(user_id, f"❌ Kanal tapylmady ýa-da botda ýeterlik rugsat ýok: {str(e)}")
                return
            
            with closing(sqlite3.connect('suliksponsor.db', check_same_thread=False)) as conn:
                try:
                    with conn:
                        cur = conn.execute("SELECT MAX(position) FROM sponsors")
                        max_position = cur.fetchone()[0] or 0
                        conn.execute("INSERT OR IGNORE INTO sponsors (channel_id, link, position) VALUES (?, ?, ?)", 
                                    (channel_id, text, max_position + 1))
                    
                    channel_name = get_channel_name(channel_id=channel_id)
                    bot.send_message(user_id, f"✅ Sponsor kanal üstünlikli goşuldy:\n\n📢 Ady: {channel_name}\n🔗 Link: {text}\n🆔 ID: {channel_id}\n#️⃣ Pozisiýa: {max_position + 1}")
                    admin_states.pop(user_id)
                    
                except sqlite3.IntegrityError:
                    bot.send_message(user_id, "❌ Bu kanal eýýäm goşulypdyr!")
                except Exception as e:
                    logging.error(f"Sponsor goşmak ýalňyşlygy: {str(e)}")
                    bot.send_message(user_id, f"❌ Sponsor goşmakda ýalňyşlyk: {str(e)}")
        except Exception as e:
            bot.send_message(user_id, f"❌ Ýalňyş maglumat! Linki dogry görnüşde iberiň:\n\nMysal: https://t.me/kanal\n\nÝalňyşlyk: {str(e)}")
            logging.error(f"Sponsor goşmak ýalňyşlygy: {str(e)}")

    elif state["action"] == "edit_start_text":
        try:
            set_setting('start_text', message.text.strip())
            bot.send_message(user_id, "✅ Start teksti üstünlikli üýtgedildi!")
            admin_states.pop(user_id)
        except Exception as e:
            logging.error(f"Start tekst üýtgetmek ýalňyşlygy: {str(e)}")
            bot.send_message(user_id, f"❌ Start tekst üýtgetmekde ýalňyşlyk: {str(e)}")

    elif state["action"] == "edit_vpn_code":
        try:
            set_setting('vpn_code', message.text.strip())
            bot.send_message(user_id, "✅ VPN kody üstünlikli üýtgedildi!")
            admin_states.pop(user_id)
        except Exception as e:
            logging.error(f"VPN kod üýtgetmek ýalňyşlygy: {str(e)}")
            bot.send_message(user_id, f"❌ VPN kod üýtgetmekde ýalňyşlyk: {str(e)}")

    elif state["action"] == "set_sponsor_position":
        try:
            new_position = int(message.text.strip())
            success, msg = update_channel_position('sponsor', state["sponsor_id"], new_position)
            bot.send_message(user_id, msg)
            if success:
                admin_states.pop(user_id)
        except ValueError:
            bot.send_message(user_id, "❌ San iberiň! (meselem, 1, 2, 3...)")
        except Exception as e:
            logging.error(f"Sponsor pozisiýasyny üýtgetmek ýalňyşlygy: {str(e)}")
            bot.send_message(user_id, f"❌ Sponsor pozisiýasyny üýtgetmekde ýalňyşlyk: {str(e)}")

    elif state["action"] == "set_addlist_position":
        try:
            new_position = int(message.text.strip())
            success, msg = update_channel_position('addlist', state["addlist_id"], new_position)
            bot.send_message(user_id, msg)
            if success:
                admin_states.pop(user_id)
        except ValueError:
            bot.send_message(user_id, "❌ San iberiň! (meselem, 1, 2, 3...)")
        except Exception as e:
            logging.error(f"Addlist pozisiýasyny üýtgetmek ýalňyşlygy: {str(e)}")
            bot.send_message(user_id, f"❌ Addlist pozisiýasyny üýtgetmekde ýalňyşlyk: {str(e)}")

    elif state["action"] == "adding_addlist":
        text = message.text.strip()
        try:
            lines = [line.strip() for line in text.splitlines() if line.strip()]
            if len(lines) != 2:
                bot.send_message(user_id, "❌ Ýalňyş format! Addlist adyny we linkini iki setirde iberiň:\n\nMysal:\nAddlist ady\nhttps://t.me/kanal")
                return
            
            name, link = lines
            if not link.startswith('https://t.me/'):
                bot.send_message(user_id, "❌ Ýalňyş link! Link 'https://t.me/' bilen başlamaly:\n\nMysal:\nAddlist ady\nhttps://t.me/kanal")
                return
            
            with closing(sqlite3.connect('suliksponsor.db', check_same_thread=False)) as conn:
                try:
                    with conn:
                        cur = conn.execute("SELECT MAX(position) FROM addlists")
                        max_position = cur.fetchone()[0] or 0
                        conn.execute("INSERT OR IGNORE INTO addlists (name, link, position) VALUES (?, ?, ?)", 
                                   (name, link, max_position + 1))
                    
                    bot.send_message(user_id, f"✅ Addlist üstünlikli goşuldy:\n\n🔗 Ady: {name}\n📎 Link: {link}\n#️⃣ Pozisiýa: {max_position + 1}")
                    admin_states.pop(user_id)
                    
                except sqlite3.IntegrityError:
                    bot.send_message(user_id, "❌ Bu addlist eýýäm goşulypdyr!")
                except Exception as e:
                    logging.error(f"Addlist goşmak ýalňyşlygy: {str(e)}")
                    bot.send_message(user_id, f"❌ Addlist goşmakda ýalňyşlyk: {str(e)}")
        except Exception as e:
            bot.send_message(user_id, f"❌ Ýalňyş maglumat! Addlist adyny we linkini dogry görnüşde iberiň:\n\nMysal:\nAddlist ady\nhttps://t.me/kanal\n\nÝalňyşlyk: {str(e)}")
            logging.error(f"Addlist goşmak ýalňyşlygy: {str(e)}")

    elif state["action"] == "broadcast_text":
        try:
            with closing(sqlite3.connect('suliksponsor.db', check_same_thread=False)) as conn:
                cur = conn.execute("SELECT user_id FROM users")
                users = cur.fetchall()
                
            total_users = len(users)
            success_count = 0
            fail_count = 0
            
            bot.send_message(user_id, f"📢 Rassylka başlanyldy... {total_users} ulanyja iberilýär...")
            
            for user in users:
                try:
                    bot.send_message(user[0], message.text, parse_mode='HTML')
                    success_count += 1
                    time.sleep(0.1)
                except Exception as e:
                    fail_count += 1
                    logging.error(f"Rassylka ýalňyşlygy, ulanyjy {user[0]}: {str(e)}")
            
            result_text = f"""✅ Rassylka tamamlandy:

👥 Jemi ulanyjylar: {total_users}
✅ Üstünlikli iberilen: {success_count}
❌ Iberilmedik: {fail_count}
📊 Üstünlik: {round((success_count/total_users)*100, 2)}%"""
            
            bot.send_message(user_id, result_text)
            admin_states.pop(user_id)
            
        except Exception as e:
            logging.error(f"Rassylka ýalňyşlygy: {str(e)}")
            bot.send_message(user_id, f"❌ Rassylka ibermekde ýalňyşlyk: {str(e)}")
            admin_states.pop(user_id)

    elif state["action"] == "channel_post_content":
        try:
            if message.text and message.text.strip().lower() in ['ýatyr', 'cancel', 'stop']:
                admin_states.pop(user_id)
                bot.send_message(user_id, "❌ Post iberilmegi ýatyruldy.")
                return

            if message.text:
                state["data"]["text"] = message.text
                state["action"] = "channel_post_buttons"
                bot.send_message(user_id, 
                    "✅ Tekst kabul edildi. Indi inlayn düwmeler goşmak isleýäňizmi?\n\n"
                    "• Düwme goşmak üçin: \"Düwme ady\\nhttps://link.com\" görnüşinde iberiň\n"
                    "• Düwme goşmak islemeýän bolsaňyz: \"Tamam\" diýip ýazyň\n"
                    "• Birnäçe düwme goşmak bolýar")

            elif message.photo:
                state["data"]["photo"] = message.photo[-1].file_id
                state["data"]["text"] = message.caption or ""
                state["action"] = "channel_post_buttons"
                bot.send_message(user_id, 
                    "✅ Surat kabul edildi. Indi inlayn düwmeler goşmak isleýäňizmi?\n\n"
                    "• Düwme goşmak üçin: \"Düwme ady\\nhttps://link.com\" görnüşinde iberiň\n"
                    "• Düwme goşmak islemeýän bolsaňyz: \"Tamam\" diýip ýazyň")

            elif message.video:
                state["data"]["video"] = message.video.file_id
                state["data"]["text"] = message.caption or ""
                state["action"] = "channel_post_buttons"
                bot.send_message(user_id, 
                    "✅ Wideo kabul edildi. Indi inlayn düwmeler goşmak isleýäňizmi?\n\n"
                    "• Düwme goşmak üçin: \"Düwme ady\\nhttps://link.com\" görnüşinde iberiň\n"
                    "• Düwme goşmak islemeýän bolsaňyz: \"Tamam\" diýip ýazyň")

            elif message.document:
                state["data"]["document"] = message.document.file_id
                state["data"]["text"] = message.caption or ""
                state["action"] = "channel_post_buttons"
                bot.send_message(user_id, 
                    "✅ Dokument kabul edildi. Indi inlayn düwmeler goşmak isleýäňizmi?\n\n"
                    "• Düwme goşmak üçin: \"Düwme ady\\nhttps://link.com\" görnüşinde iberiň\n"
                    "• Düwme goşmak islemeýän bolsaňyz: \"Tamam\" diýip ýazyň")

        except Exception as e:
            logging.error(f"Kanal post mazmunyny işlemekde ýalňyşlyk: {str(e)}")
            bot.send_message(user_id, f"❌ Post mazmunyny işlemekde ýalňyşlyk: {str(e)}")

    elif state["action"] == "channel_post_buttons":
        try:
            if message.text and message.text.strip().lower() == 'tamam':
                # Inlayn düwmeleri döretmek
                markup = None
                if state["data"]["buttons"]:
                    markup = types.InlineKeyboardMarkup(row_width=2)
                    for btn in state["data"]["buttons"]:
                        markup.add(types.InlineKeyboardButton(btn["name"], url=btn["link"]))
                
                # Posty admina görkezmek we tassyklama soramak
                sponsors = get_sponsors()
                total_channels = len(sponsors)
                
                preview_text = f"""📢 **POST ÖŇ GÖRÜNİŞİ**

{state["data"]["text"] if state["data"]["text"] else "❌ Tekst ýok"}

📊 **Bu post {total_channels} kanala iberiler:**
"""
                
                for i, sponsor in enumerate(sponsors[:10], 1):  # Ilkinji 10 kanaly görkez
                    channel_name = get_channel_name(channel_id=sponsor[1])
                    preview_text += f"{i}. {channel_name}\n"
                
                if total_channels > 10:
                    preview_text += f"... we {total_channels - 10} sany kanal\n"
                
                preview_text += f"\n**Posty kanallara ibermek isleýäňizmi?**"
                
                # Tassyklama düwmeleri
                confirm_markup = types.InlineKeyboardMarkup()
                confirm_markup.row(
                    types.InlineKeyboardButton("✅ ÝOLLA", callback_data="confirm_post_send"),
                    types.InlineKeyboardButton("❌ ÝATYR", callback_data="confirm_post_cancel")
                )
                
                # Posty görkezmek
                if state["data"]["photo"]:
                    bot.send_photo(user_id, state["data"]["photo"], 
                                 caption=preview_text, 
                                 reply_markup=confirm_markup, 
                                 parse_mode='Markdown')
                elif state["data"]["video"]:
                    bot.send_video(user_id, state["data"]["video"], 
                                 caption=preview_text, 
                                 reply_markup=confirm_markup, 
                                 parse_mode='Markdown')
                elif state["data"]["document"]:
                    bot.send_document(user_id, state["data"]["document"], 
                                    caption=preview_text, 
                                    reply_markup=confirm_markup, 
                                    parse_mode='Markdown')
                else:
                    bot.send_message(user_id, preview_text, 
                                   reply_markup=confirm_markup, 
                                   parse_mode='Markdown')
                
                # Post maglumatlaryny saklamak
                admin_states[user_id] = {
                    "action": "post_confirmed",
                    "post_data": {
                        "text": state["data"]["text"],
                        "photo": state["data"]["photo"],
                        "video": state["data"]["video"],
                        "document": state["data"]["document"],
                        "markup": markup
                    }
                }
                
            else:
                text = message.text.strip()
                lines = [line.strip() for line in text.splitlines() if line.strip()]
                if len(lines) != 2:
                    bot.send_message(user_id, "❌ Ýalňyş format! Düwme adyny we linkini iki setirde iberiň:\n\nDüwme ady\nhttps://link.com")
                    return
                
                name, link = lines
                if not link.startswith('https://'):
                    bot.send_message(user_id, "❌ Ýalňyş link! Link 'https://' bilen başlamaly:\n\nDüwme ady\nhttps://link.com")
                    return
                
                state["data"]["buttons"].append({"name": name, "link": link})
                bot.send_message(user_id, f"✅ Düwme goşuldy: {name}\n\nBaşga düwme goşmak isleýäňizmi? Ýa-da 'Tamam' diýip ýazyň.")
                
        except Exception as e:
            logging.error(f"Kanal post düwmelerini işlemekde ýalňyşlyk: {str(e)}")
            bot.send_message(user_id, f"❌ Post düwmelerini işlemekde ýalňyşlyk: {str(e)}")

# Başga habarlar üçin işleyji
@bot.message_handler(func=lambda message: True)
def handle_other_messages(message):
    if message.chat.type == 'private':
        welcome_msg = get_setting('welcome_message')
        if not welcome_msg:
            welcome_msg = "Salam! Boty işletmek üçin /start buýrugyny ulanyň."
        
        bot.send_message(message.chat.id, welcome_msg)

if __name__ == "__main__":
    try:
        logging.info("Bot işläp başlady...")
        print("Bot işläp başlady...")
        bot.infinity_polling(timeout=60, long_polling_timeout=60)
    except Exception as e:
        logging.error(f"Bot işinde ýalňyşlyk: {str(e)}")
        print(f"Bot işinde ýalňyşlyk: {str(e)}")
        for admin_id in ADMIN_IDS:
            try:
                bot.send_message(admin_id, f"❌ Bot durdy! Sebäbi: {str(e)}")
            except:
                pass 