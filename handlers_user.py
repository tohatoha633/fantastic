from aiogram import Router, types, F, Bot
from aiogram.filters import CommandStart, CommandObject, StateFilter
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from config import CHANNEL_ID, CHANNEL_URL
from database import SessionLocal, Anime, Episode, User, Settings, MandatoryChannel
from keyboards import get_episode_nav_kb

router = Router()
db = SessionLocal()

# Epizod yuborish funksiyasi (yordamchi)
async def send_episode(message_or_callback, anime_id, ep_num):
    ep = db.query(Episode).filter(Episode.anime_id == anime_id, Episode.episode_number == ep_num).first()
    
    if not ep:
        if isinstance(message_or_callback, types.CallbackQuery):
            await message_or_callback.answer("Bu qism hali yo'q!", show_alert=True)
        else:
            await message_or_callback.answer("Bu qism topilmadi.")
        return

    # Keyingi qism bormi?
    next_ep = db.query(Episode).filter(Episode.anime_id == anime_id, Episode.episode_number == ep_num + 1).first()
    has_next = next_ep is not None
    
    kb = get_episode_nav_kb(anime_id, ep_num, has_next)
    caption = f"📺 <b>{ep.anime.title}</b>\n🔢 <b>{ep_num}-qism</b>\n\n🤖 @AniDreamsBot"

    if isinstance(message_or_callback, types.CallbackQuery):
        # Agar tugma bosilgan bo'lsa, eski videoni o'chirmasdan yangisini yuboramiz (yoki edit qilamiz)
        await message_or_callback.message.answer_video(video=ep.file_id, caption=caption, reply_markup=kb, parse_mode="HTML")
        await message_or_callback.answer()
    else:
        # Agar start komandasi bo'lsa
        await message_or_callback.answer_video(video=ep.file_id, caption=caption, reply_markup=kb, parse_mode="HTML")

# --- Majburiy obuna funksiyalari ---
async def get_missing_channels(user_id: int, bot: Bot):
    missing = []
    
    # 2. Qo'shimcha majburiy kanallar
    mandatory = db.query(MandatoryChannel).all()
    for ch in mandatory:
        try:
            m = await bot.get_chat_member(chat_id=ch.channel_id, user_id=user_id)
            if m.status not in ["creator", "administrator", "member"]:
                missing.append({"title": f"📢 {ch.title}", "url": ch.channel_url})
        except Exception:
            # Bot admin bo'lmasa ham ro'yxatga qo'shamiz
            missing.append({"title": f"📢 {ch.title}", "url": ch.channel_url})
            
    return missing

async def check_sub(user_id: int, bot: Bot):
    missing = await get_missing_channels(user_id, bot)
    return len(missing) == 0

async def ask_sub(message: types.Message, bot: Bot):
    buttons = []
    
    # 2. Barcha majburiy kanallar
    mandatory = db.query(MandatoryChannel).all()
    for ch in mandatory:
        buttons.append([InlineKeyboardButton(text=f"📢 {ch.title}", url=ch.channel_url)])
        
    buttons.append([InlineKeyboardButton(text="✅ Tekshirish", callback_data="check_subscription")])
    
    kb = InlineKeyboardMarkup(inline_keyboard=buttons)
    await message.answer("⚠️ <b>Diqqat!</b>\nBotdan foydalanish uchun quyidagi kanallarga a'zo bo'ling:", reply_markup=kb, parse_mode="HTML")

@router.callback_query(F.data == "check_subscription")
async def callback_check_sub(callback: types.CallbackQuery, bot: Bot):
    missing = await get_missing_channels(callback.from_user.id, bot)
    
    if not missing:
        await callback.message.delete()
        await callback.message.answer("✅ <b>Rahmat!</b> Obuna tasdiqlandi.\nBotdan foydalanishingiz mumkin.", parse_mode="HTML")
    else:
        buttons = []
        for m in missing:
            buttons.append([InlineKeyboardButton(text=m['title'], url=m['url'])])
        buttons.append([InlineKeyboardButton(text="✅ Tekshirish", callback_data="check_subscription")])
        
        kb = InlineKeyboardMarkup(inline_keyboard=buttons)
        try:
            await callback.message.edit_text("❌ <b>Quyidagi kanallarga a'zo bo'lmadingiz:</b>\nIltimos, a'zo bo'lib qayta tekshiring:", reply_markup=kb, parse_mode="HTML")
        except:
            await callback.answer("Hali ham a'zo bo'lmadingiz!", show_alert=True)
# -----------------------------------

@router.message(CommandStart())
async def cmd_start(message: types.Message, command: CommandObject, bot: Bot):
    if not await check_sub(message.from_user.id, bot):
        await ask_sub(message, bot)
        return

    # Foydalanuvchini bazaga qo'shish
    user_id = message.from_user.id
    if not db.query(User).filter(User.telegram_id == user_id).first():
        try:
            new_user = User(
                telegram_id=user_id,
                full_name=message.from_user.full_name,
                username=message.from_user.username
            )
            db.add(new_user)
            db.commit()
        except:
            db.rollback()

    args = command.args
    
    # Agar user kanal tugmasidan o'tgan bo'lsa (start=ep_1_5)
    if args and args.startswith("ep_"):
        try:
            _, anime_id, ep_num = args.split("_")
            await send_episode(message, int(anime_id), int(ep_num))
            return
        except:
            pass

    await message.answer(
        f"👋 Salom {message.from_user.full_name}!\n"
        "<b>Ani Dreams</b> botiga xush kelibsiz.\n"
        "Anime ko'rish uchun uning nomini yozing 👇",
        parse_mode="HTML"
    )

# Anime qidirish
@router.message(F.text, StateFilter(None))
async def search_anime(message: types.Message, bot: Bot):
    if not await check_sub(message.from_user.id, bot):
        await ask_sub(message, bot)
        return

    query = message.text
    animes = db.query(Anime).filter(Anime.title.ilike(f"%{query}%")).limit(5).all()
    
    if not animes:
        await message.answer("😔 Hech narsa topilmadi.")
        return

    await message.answer(f"🔍 <b>'{query}'</b> bo'yicha natijalar:", parse_mode="HTML")

    for anime in animes:
        # 1-qismni topamiz
        first_ep = db.query(Episode).filter(Episode.anime_id == anime.id, Episode.episode_number == 1).first()
        
        caption = f"📺 <b>{anime.title}</b>\n"
        if anime.description:
            caption += f"📝 {anime.description}\n"

        kb = None
        if first_ep:
            kb = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="▶️ Tomosha qilish", callback_data=f"watch_{anime.id}_1")]
            ])
        else:
            caption += "\n⚠️ Hali qismlar yuklanmagan."

        if anime.photo_id:
            await message.answer_photo(photo=anime.photo_id, caption=caption, reply_markup=kb, parse_mode="HTML")
        else:
            await message.answer(text=caption, reply_markup=kb, parse_mode="HTML")

@router.callback_query(F.data.startswith("watch_"))
async def callback_watch(callback: types.CallbackQuery):
    _, anime_id, ep_num = callback.data.split("_")
    await send_episode(callback, int(anime_id), int(ep_num))