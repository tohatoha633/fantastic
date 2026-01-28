from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, ReplyKeyboardMarkup, KeyboardButton

# --- ADMIN TUGMALARI ---
admin_main_kb = ReplyKeyboardMarkup(
    keyboard=[
        [KeyboardButton(text="➕ Anime qo'shish"), KeyboardButton(text="🎬 Epizod qo'shish")],
        [KeyboardButton(text="📢 Reklama"), KeyboardButton(text="📊 Statistika")],
        [KeyboardButton(text="⚙️ Kanal Sozlamalari"), KeyboardButton(text="🗑 Anime o'chirish")],
        [KeyboardButton(text="➕ Kanal qo'shish"), KeyboardButton(text="📋 Kanallar ro'yxati")],
        [KeyboardButton(text="➕ Majburiy Obuna"), KeyboardButton(text="🗑 Majburiy Obuna O'chirish")],
        [KeyboardButton(text="➕ Admin qo'shish"), KeyboardButton(text="📋 Adminlar ro'yxati")]
    ],
    resize_keyboard=True
)

# --- USER TUGMALARI ---
def get_episode_nav_kb(anime_id, current_ep, has_next):
    buttons = []
    # Oldingi qism
    if current_ep > 1:
        buttons.append(InlineKeyboardButton(text="⬅️ Oldingi", callback_data=f"watch_{anime_id}_{current_ep-1}"))
    
    # Keyingi qism
    if has_next:
        buttons.append(InlineKeyboardButton(text="Keyingi ➡️", callback_data=f"watch_{anime_id}_{current_ep+1}"))
    
    return InlineKeyboardMarkup(inline_keyboard=[buttons])

def get_channel_post_kb(anime_id, ep_num, bot_username):
    url = f"https://t.me/{bot_username}?start=ep_{anime_id}_{ep_num}"
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="▶️ Animeni ko'rish", url=url)]
    ])