import asyncio
from aiogram import Router, types, F, Bot
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from config import ADMIN_IDS, CHANNEL_ID, CHANNEL_URL
from states import AddAnimeState, AddEpisodeState, DeleteAnimeState, BroadcastState, ChangeChannelState, AddChannelState, AddMandatoryChannelState, AddAdminState
from database import SessionLocal, Anime, Episode, User, Settings, Channel, MandatoryChannel, Admin
from keyboards import admin_main_kb, get_channel_post_kb

router = Router()
db = SessionLocal()

# Admin ekanligini tekshirish uchun filtr
def is_admin(user_id):
    if user_id in ADMIN_IDS:
        return True
    return db.query(Admin).filter(Admin.user_id == user_id).first() is not None

@router.message(Command("admin"))
async def cmd_admin(message: types.Message):
    if is_admin(message.from_user.id):
        await message.answer("👨‍💼 Admin panelga xush kelibsiz!", reply_markup=admin_main_kb)
    else:
        await message.answer("Siz admin emassiz.")

# --- 1. ANIME QO'SHISH ---
@router.message(F.text == "➕ Anime qo'shish")
async def start_add_anime(message: types.Message, state: FSMContext):
    if not is_admin(message.from_user.id): return
    await state.clear()
    await message.answer("Anime nomini yozing:")
    await state.set_state(AddAnimeState.waiting_for_title)

@router.message(AddAnimeState.waiting_for_title)
async def process_anime_title(message: types.Message, state: FSMContext):
    # Agar anime allaqachon bor bo'lsa, xatolik bermaslik uchun tekshiramiz
    if db.query(Anime).filter(Anime.title.ilike(message.text)).first():
        await message.answer("⚠️ Bunday nomli anime allaqachon mavjud! Boshqa nom yozing.")
        return

    await state.update_data(title=message.text)
    await message.answer("Anime haqida qisqacha ma'lumot yozing:")
    await state.set_state(AddAnimeState.waiting_for_desc)

@router.message(AddAnimeState.waiting_for_desc)
async def process_anime_desc(message: types.Message, state: FSMContext):
    await state.update_data(description=message.text)
    await message.answer("Endi anime uchun rasm (poster) yuboring:")
    await state.set_state(AddAnimeState.waiting_for_photo)

@router.message(AddAnimeState.waiting_for_photo, F.photo)
async def process_anime_photo(message: types.Message, state: FSMContext):
    data = await state.get_data()
    photo_id = message.photo[-1].file_id
    
    new_anime = Anime(
        title=data['title'], 
        description=data['description'],
        photo_id=photo_id
    )
    db.add(new_anime)
    db.commit()
    db.refresh(new_anime) # ID sini olish uchun
    
    # Yangi ma'lumotlarni saqlaymiz
    await state.update_data(anime_id=new_anime.id, anime_title=new_anime.title, current_ep=1, added_episodes=[])
    
    await message.answer(f"✅ <b>{new_anime.title}</b> bazaga qo'shildi!\n\nEndi 1-qism videosini yuboring:", parse_mode="HTML")
    await state.set_state(AddAnimeState.waiting_for_video)

@router.message(AddAnimeState.waiting_for_video, F.video)
async def process_anime_video(message: types.Message, state: FSMContext):
    data = await state.get_data()
    video_id = message.video.file_id
    ep_num = data['current_ep']
    
    # Epizodni saqlash
    new_ep = Episode(
        anime_id=data['anime_id'],
        episode_number=ep_num,
        file_id=video_id
    )
    db.add(new_ep)
    db.commit()
    
    # Qo'shilgan qismlar ro'yxatini yangilash
    added_eps = data.get('added_episodes', [])
    added_eps.append(ep_num)
    await state.update_data(added_episodes=added_eps)
    
    # "Yana qo'shasizmi?" tugmasi
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Ha", callback_data="add_anime_yes"), InlineKeyboardButton(text="Yo'q", callback_data="add_anime_no")]
    ])
    await message.answer(f"✅ {ep_num}-qism saqlandi. Yana qism qo'shasizmi?", reply_markup=kb)
    await state.set_state(AddAnimeState.waiting_for_next_ep_decision)

@router.callback_query(AddAnimeState.waiting_for_next_ep_decision)
async def process_next_ep_decision(callback: types.CallbackQuery, state: FSMContext):
    if callback.data == "add_anime_yes":
        data = await state.get_data()
        next_ep = data['current_ep'] + 1
        await state.update_data(current_ep=next_ep)
        await callback.message.answer(f"{next_ep}-qism videosini yuboring:")
        await state.set_state(AddAnimeState.waiting_for_video)
        
    elif callback.data == "add_anime_no":
        # Kanallarni bazadan olish
        channels = db.query(Channel).all()
        
        # Agar kanallar bo'lmasa, config dagi asosiy kanalni qo'shamiz
        if not channels:
            default_ch = Channel(name="Asosiy Kanal", telegram_id=CHANNEL_ID)
            db.add(default_ch)
            db.commit()
            channels = [default_ch]
            
        # Kanallar ro'yxatini chiqarish va ID larini saqlash
        channel_map = {i+1: ch.id for i, ch in enumerate(channels)}
        await state.update_data(channel_map=channel_map)
        
        msg = "Qaysi kanallarga post qilay? (Raqamlarni yozing, masalan: 1 2)\n\n"
        for i, ch in enumerate(channels):
            msg += f"{i+1}. {ch.name}\n"
            
        await callback.message.answer(msg)
        await state.set_state(AddAnimeState.waiting_for_channels)
    
    await callback.answer()

@router.message(AddAnimeState.waiting_for_channels)
async def process_channel_selection(message: types.Message, state: FSMContext, bot: Bot):
    data = await state.get_data()
    channel_map = data.get('channel_map', {})
    added_eps = data.get('added_episodes', [])
    anime_id = data['anime_id']
    anime_title = data['anime_title']
    
    # Tanlangan raqamlarni ajratib olish
    selected_indices = [int(x) for x in message.text.split() if x.isdigit()]
    selected_channel_ids = [channel_map[i] for i in selected_indices if i in channel_map]
    
    bot_info = await bot.get_me()
    anime = db.query(Anime).filter(Anime.id == anime_id).first()
    count = 0
    
    for ch_db_id in selected_channel_ids:
        channel = db.query(Channel).filter(Channel.id == ch_db_id).first()
        if channel:
            for ep_num in added_eps:
                kb = get_channel_post_kb(anime_id, ep_num, bot_info.username)
                
                caption = f"📺 <b>{anime.title}</b>\n"
                if anime.description:
                    caption += f"📝 {anime.description}\n\n"
                caption += f"🔢 <b>{ep_num}-qism</b>\n\n👉 @{bot_info.username}"

                try:
                    if anime.photo_id:
                        await bot.send_photo(chat_id=channel.telegram_id, photo=anime.photo_id, caption=caption, reply_markup=kb, parse_mode="HTML")
                    else:
                        await bot.send_message(chat_id=channel.telegram_id, text=caption, reply_markup=kb, parse_mode="HTML")
                        
                    count += 1
                    await asyncio.sleep(0.05) # Spam bo'lmasligi uchun
                except Exception as e:
                    await message.answer(f"⚠️ Xatolik ({channel.name}): {e}")

    await message.answer(f"✅ Jami {count} ta post yuborildi. Anime qo'shish yakunlandi!")
    await state.clear()

# --- 2. EPIZOD QO'SHISH ---
@router.message(F.text == "🎬 Epizod qo'shish")
async def start_add_ep(message: types.Message, state: FSMContext):
    if not is_admin(message.from_user.id): return
    await message.answer("Qaysi animega qism qo'shmoqchisiz? (Nomini aniq yozing)")
    await state.set_state(AddEpisodeState.waiting_for_anime_name)

@router.message(AddEpisodeState.waiting_for_anime_name)
async def process_ep_anime(message: types.Message, state: FSMContext):
    anime = db.query(Anime).filter(Anime.title.ilike(f"%{message.text}%")).first()
    if not anime:
        await message.answer("Bunday anime topilmadi. Qaytadan urinib ko'ring yoki avval animeni yarating.")
        return
    
    await state.update_data(anime_id=anime.id, anime_title=anime.title)
    await message.answer(f"Tanlandi: {anime.title}\nNechanchi qism? (Raqam yozing)")
    await state.set_state(AddEpisodeState.waiting_for_episode_number)

@router.message(AddEpisodeState.waiting_for_episode_number)
async def process_ep_num(message: types.Message, state: FSMContext):
    if not message.text.isdigit():
        await message.answer("Iltimos, faqat raqam yozing.")
        return
    await state.update_data(ep_num=int(message.text))
    await message.answer("Endi videoni yuboring:")
    await state.set_state(AddEpisodeState.waiting_for_video)

@router.message(AddEpisodeState.waiting_for_video, F.video)
async def process_ep_video(message: types.Message, state: FSMContext, bot: Bot):
    data = await state.get_data()
    video_id = message.video.file_id
    
    # Bazaga saqlash
    new_ep = Episode(
        anime_id=data['anime_id'],
        episode_number=data['ep_num'],
        file_id=video_id
    )
    db.add(new_ep)
    db.commit()
    
    await message.answer(f"✅ {data['anime_title']} {data['ep_num']}-qism saqlandi!")
    
    # Kanalga chiqarish
    bot_info = await bot.get_me()
    kb = get_channel_post_kb(data['anime_id'], data['ep_num'], bot_info.username)
    
    # Anime ma'lumotlarini olish (Rasm va Tavsif uchun)
    anime = db.query(Anime).filter(Anime.id == data['anime_id']).first()
    
    caption = f"📺 <b>{anime.title}</b>\n"
    if anime.description:
        caption += f"📝 {anime.description}\n\n"
    caption += f"🔢 <b>{data['ep_num']}-qism</b>\n\n👉 @{bot_info.username}"
    
    # Kanalga yuborish (xatolik bo'lsa ham bot to'xtamasligi uchun try-except)
    try:
        # Dinamik kanal ID sini olish
        setting = db.query(Settings).filter(Settings.key == "channel_id").first()
        target_channel_id = setting.value if setting else CHANNEL_ID

        if anime.photo_id:
            await bot.send_photo(
                chat_id=target_channel_id,
                photo=anime.photo_id,
                caption=caption,
                reply_markup=kb,
                parse_mode="HTML"
            )
        else:
            await bot.send_message(
                chat_id=target_channel_id,
                text=caption,
                reply_markup=kb,
                parse_mode="HTML"
            )
        await message.answer("📢 Kanalga post joylandi!")
    except Exception as e:
        await message.answer(f"⚠️ Kanalga joylashda xatolik (ID to'g'rimi?): {e}")

    await state.clear()

# --- QO'SHIMCHA ADMIN TUGMALARI ---
@router.message(F.text == "📊 Statistika")
async def cmd_stats(message: types.Message):
    if not is_admin(message.from_user.id): return
    
    user_count = db.query(User).count()
    anime_count = db.query(Anime).count()
    ep_count = db.query(Episode).count()
    
    text = (f"📊 <b>Bot Statistikasi:</b>\n\n"
            f"👤 Foydalanuvchilar: {user_count}\n"
            f"📺 Animelar: {anime_count}\n"
            f"🎬 Epizodlar: {ep_count}")
    await message.answer(text, parse_mode="HTML")

@router.message(F.text == "📢 Reklama")
async def cmd_broadcast(message: types.Message, state: FSMContext):
    if not is_admin(message.from_user.id): return
    await message.answer("📢 Reklama xabarini yuboring (matn, rasm, video...):")
    await state.set_state(BroadcastState.waiting_for_message)

@router.message(BroadcastState.waiting_for_message)
async def receive_broadcast_message(message: types.Message, state: FSMContext):
    # Xabar ID va Chat ID ni saqlab olamiz
    await state.update_data(msg_id=message.message_id, from_chat_id=message.chat.id)
    
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📌 Ha, Pin qilinsin", callback_data="broadcast_pin_yes")],
        [InlineKeyboardButton(text="❌ Yo'q, shart emas", callback_data="broadcast_pin_no")]
    ])
    await message.answer("Xabar yuborilgach, uni kanallarda qadab qo'yishni (Pin) xohlaysizmi?", reply_markup=kb)
    await state.set_state(BroadcastState.waiting_for_pin_decision)

@router.callback_query(BroadcastState.waiting_for_pin_decision)
async def execute_broadcast(callback: types.CallbackQuery, state: FSMContext, bot: Bot):
    should_pin = (callback.data == "broadcast_pin_yes")
    data = await state.get_data()
    msg_id = data['msg_id']
    from_chat_id = data['from_chat_id']

    try:
        users = db.query(User).all()
        channels = db.query(Channel).all()
        
        # Asosiy kanalni olish
        s_id = db.query(Settings).filter(Settings.key == "channel_id").first()
        main_channel_id = s_id.value if s_id else CHANNEL_ID
        
        # Barcha maqsadli kanallar ro'yxati
        target_channels = set()
        if main_channel_id:
            target_channels.add(str(main_channel_id))
        for ch in channels:
            target_channels.add(str(ch.telegram_id))

        total_users = len(users)
        total_channels = len(target_channels)
        
        sent_users = 0
        blocked_users = 0
        sent_channels = 0
        failed_channels = 0
        
        status_msg = await callback.message.edit_text(f"🚀 Xabar yuborish boshlandi...\n👤 Foydalanuvchilar: {total_users}\n📢 Kanallar: {total_channels}")
        
        # 1. Foydalanuvchilarga yuborish
        for i, user in enumerate(users):
            try:
                await bot.copy_message(chat_id=user.telegram_id, from_chat_id=from_chat_id, message_id=msg_id)
                sent_users += 1
                await asyncio.sleep(0.05)
            except Exception:
                blocked_users += 1
                
            if (i + 1) % 20 == 0:
                try:
                    await status_msg.edit_text(
                        f"🚀 Yuborilmoqda...\n"
                        f"👤 Users: {sent_users}/{total_users} (❌ {blocked_users})\n"
                        f"📢 Kanallar: Kutilmoqda..."
                    )
                except: pass

        # 2. Kanallarga yuborish
        for ch_id in target_channels:
            try:
                sent_msg = await bot.copy_message(chat_id=ch_id, from_chat_id=from_chat_id, message_id=msg_id)
                sent_channels += 1
                
                # Agar pin qilish so'ralgan bo'lsa
                if should_pin:
                    try:
                        await bot.pin_chat_message(chat_id=ch_id, message_id=sent_msg.message_id)
                    except: pass # Pin qilishda xatolik bo'lsa (huquq yo'q bo'lsa) to'xtab qolmasin
                
                await asyncio.sleep(0.05)
            except Exception:
                failed_channels += 1

        await status_msg.edit_text(
            f"🏁 <b>Reklama yakunlandi!</b>\n\n"
            f"👤 Foydalanuvchilar:\n✅ Yuborildi: {sent_users}\n❌ Bloklangan: {blocked_users}\n\n"
            f"📢 Kanallar:\n✅ Yuborildi: {sent_channels}\n❌ Xatolik: {failed_channels}", 
            parse_mode="HTML"
        )
    except Exception as e:
        await callback.message.answer(f"❌ Xatolik yuz berdi: {e}")
    await state.clear()

@router.message(F.text == "⚙️ Kanal Sozlamalari")
async def cmd_settings(message: types.Message):
    if not is_admin(message.from_user.id): return
    
    s_id = db.query(Settings).filter(Settings.key == "channel_id").first()
    current_id = s_id.value if s_id else CHANNEL_ID
    
    s_url = db.query(Settings).filter(Settings.key == "channel_url").first()
    current_url = s_url.value if s_url else CHANNEL_URL

    text = (f"⚙️ <b>Kanal Sozlamalari</b>\n\n"
            f"🆔 ID: {current_id}\n"
            f"🔗 URL: {current_url}")
            
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🆔 ID o'zgartirish", callback_data="set_channel_id")],
        [InlineKeyboardButton(text="🔗 URL o'zgartirish", callback_data="set_channel_url")]
    ])
    
    await message.answer(text, reply_markup=kb, parse_mode="HTML")

@router.callback_query(F.data == "set_channel_id")
async def start_change_id(callback: types.CallbackQuery, state: FSMContext):
    await callback.message.answer("Yangi Kanal ID sini yozing yoki kanaldan biror xabarni forward qiling:")
    await state.set_state(ChangeChannelState.waiting_for_channel)
    await callback.answer()

@router.callback_query(F.data == "set_channel_url")
async def start_change_url(callback: types.CallbackQuery, state: FSMContext):
    await callback.message.answer("Yangi Kanal havolasini (URL) yozing (masalan: https://t.me/MeningKanalim):")
    await state.set_state(ChangeChannelState.waiting_for_url)
    await callback.answer()

@router.message(ChangeChannelState.waiting_for_channel)
async def process_change_channel(message: types.Message, state: FSMContext):
    new_id = None
    if message.forward_from_chat and message.forward_from_chat.type == "channel":
        new_id = str(message.forward_from_chat.id)
    elif message.text:
        new_id = message.text.strip()
    
    if not new_id:
        await message.answer("Xatolik! ID aniqlanmadi.")
        return

    setting = db.query(Settings).filter(Settings.key == "channel_id").first()
    if not setting:
        setting = Settings(key="channel_id", value=new_id)
        db.add(setting)
    else:
        setting.value = new_id
    db.commit()
    
    await message.answer(f"✅ Kanal ID o'zgartirildi: {new_id}")
    await state.clear()

@router.message(ChangeChannelState.waiting_for_url)
async def process_change_url(message: types.Message, state: FSMContext):
    new_url = message.text.strip()
    
    setting = db.query(Settings).filter(Settings.key == "channel_url").first()
    if not setting:
        setting = Settings(key="channel_url", value=new_url)
        db.add(setting)
    else:
        setting.value = new_url
    db.commit()
    
    await message.answer(f"✅ Kanal URL o'zgartirildi: {new_url}")
    await state.clear()

# --- ANIME O'CHIRISH ---
@router.message(F.text == "🗑 Anime o'chirish")
async def start_delete_anime(message: types.Message, state: FSMContext):
    if not is_admin(message.from_user.id): return
    await message.answer("⚠️ O'chirmoqchi bo'lgan anime nomini yozing:")
    await state.set_state(DeleteAnimeState.waiting_for_name)

@router.message(DeleteAnimeState.waiting_for_name)
async def process_delete_anime(message: types.Message, state: FSMContext):
    anime = db.query(Anime).filter(Anime.title.ilike(f"%{message.text}%")).first()
    
    if not anime:
        await message.answer("❌ Bunday anime topilmadi.")
        await state.clear()
        return

    # Avval epizodlarni o'chiramiz, keyin animeni
    db.query(Episode).filter(Episode.anime_id == anime.id).delete()
    db.delete(anime)
    db.commit()
    
    await message.answer(f"🗑 <b>{anime.title}</b> va uning barcha qismlari o'chirildi!", parse_mode="HTML")
    await state.clear()

# --- YANGI KANAL QO'SHISH ---
@router.message(F.text == "➕ Kanal qo'shish")
async def cmd_add_channel(message: types.Message, state: FSMContext):
    if not is_admin(message.from_user.id): return
    await message.answer("Yangi kanal uchun nom bering (masalan: 'Zaxira Kanal'):")
    await state.set_state(AddChannelState.waiting_for_name)

@router.message(AddChannelState.waiting_for_name)
async def process_channel_name(message: types.Message, state: FSMContext):
    await state.update_data(name=message.text)
    await message.answer("Endi kanal ID sini yuboring yoki o'sha kanaldan biror xabarni forward qiling:\n(Bot kanalda admin bo'lishi kerak)")
    await state.set_state(AddChannelState.waiting_for_id)

@router.message(AddChannelState.waiting_for_id)
async def process_channel_id(message: types.Message, state: FSMContext):
    new_id = None
    if message.forward_from_chat and message.forward_from_chat.type in ["channel", "supergroup", "group"]:
        new_id = message.forward_from_chat.id
    elif message.text:
        try:
            new_id = int(message.text.strip())
        except ValueError:
            pass
    
    if not new_id:
        await message.answer("Xatolik! ID aniqlanmadi. Iltimos, to'g'ri ID yozing yoki forward qiling.")
        return

    data = await state.get_data()
    new_channel = Channel(name=data['name'], telegram_id=new_id)
    db.add(new_channel)
    db.commit()
    
    await message.answer(f"✅ Kanal qo'shildi!\nNomi: {data['name']}\nID: {new_id}")
    await state.clear()

# --- KANALLAR RO'YXATI VA O'CHIRISH ---
@router.message(F.text == "📋 Kanallar ro'yxati")
async def cmd_list_channels(message: types.Message):
    if not is_admin(message.from_user.id): return
    
    channels = db.query(Channel).all()
    if not channels:
        await message.answer("📭 Hozircha qo'shimcha kanallar yo'q.")
        return

    text = "📋 <b>Qo'shilgan Kanallar:</b>\n\n"
    buttons = []
    for ch in channels:
        text += f"🔹 <b>{ch.name}</b> (ID: <code>{ch.telegram_id}</code>)\n"
        buttons.append([InlineKeyboardButton(text=f"❌ O'chirish: {ch.name}", callback_data=f"del_channel_{ch.id}")])
    
    kb = InlineKeyboardMarkup(inline_keyboard=buttons)
    await message.answer(text, reply_markup=kb, parse_mode="HTML")

@router.callback_query(F.data.startswith("del_channel_"))
async def process_delete_channel(callback: types.CallbackQuery):
    ch_id = int(callback.data.split("_")[2])
    channel = db.query(Channel).filter(Channel.id == ch_id).first()
    
    if channel:
        db.delete(channel)
        db.commit()
        await callback.answer(f"✅ {channel.name} o'chirildi!", show_alert=True)
        await callback.message.delete()
    else:
        await callback.answer("❌ Kanal topilmadi.", show_alert=True)

# --- MAJBURIY OBUNA BOSHQARUVI ---
@router.message(F.text == "➕ Majburiy Obuna")
async def cmd_add_mandatory(message: types.Message, state: FSMContext):
    if not is_admin(message.from_user.id): return
    await message.answer("Majburiy obuna uchun kanal ID sini yuboring yoki kanaldan xabar forward qiling:\n(Bot kanalda admin bo'lishi shart!)")
    await state.set_state(AddMandatoryChannelState.waiting_for_id)

@router.message(AddMandatoryChannelState.waiting_for_id)
async def process_mandatory_id(message: types.Message, state: FSMContext):
    new_id = None
    if message.forward_from_chat and message.forward_from_chat.type in ["channel", "supergroup", "group"]:
        new_id = message.forward_from_chat.id
    elif message.text:
        try:
            new_id = int(message.text.strip())
        except ValueError:
            pass
    
    if not new_id:
        await message.answer("Xatolik! ID aniqlanmadi.")
        return

    await state.update_data(channel_id=new_id)
    await message.answer("Kanal tugmasi uchun nom yozing (masalan: 'Homiy Kanal'):")
    await state.set_state(AddMandatoryChannelState.waiting_for_title)

@router.message(AddMandatoryChannelState.waiting_for_title)
async def process_mandatory_title(message: types.Message, state: FSMContext):
    await state.update_data(title=message.text)
    await message.answer("Kanal havolasini (URL) yuboring (https://t.me/...):")
    await state.set_state(AddMandatoryChannelState.waiting_for_url)

@router.message(AddMandatoryChannelState.waiting_for_url)
async def process_mandatory_url(message: types.Message, state: FSMContext):
    data = await state.get_data()
    new_ch = MandatoryChannel(
        title=data['title'],
        channel_id=data['channel_id'],
        channel_url=message.text.strip()
    )
    db.add(new_ch)
    db.commit()
    await message.answer(f"✅ Majburiy obuna kanali qo'shildi:\n{data['title']}")
    await state.clear()

@router.message(F.text == "🗑 Majburiy Obuna O'chirish")
async def cmd_list_mandatory(message: types.Message):
    if not is_admin(message.from_user.id): return
    channels = db.query(MandatoryChannel).all()
    if not channels:
        await message.answer("📭 Majburiy obuna kanallari yo'q.")
        return

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=f"❌ {ch.title}", callback_data=f"del_mandatory_{ch.id}")] for ch in channels
    ])
    await message.answer("O'chirmoqchi bo'lgan kanalingizni tanlang:", reply_markup=kb)

@router.callback_query(F.data.startswith("del_mandatory_"))
async def process_del_mandatory(callback: types.CallbackQuery):
    ch_id = int(callback.data.split("_")[2])
    db.query(MandatoryChannel).filter(MandatoryChannel.id == ch_id).delete()
    db.commit()
    await callback.answer("O'chirildi!", show_alert=True)
    await callback.message.delete()

# --- ADMIN QO'SHISH ---
@router.message(F.text == "➕ Admin qo'shish")
async def cmd_add_admin(message: types.Message, state: FSMContext):
    if not is_admin(message.from_user.id): return
    await message.answer("Yangi adminning Telegram ID sini yuboring:")
    await state.set_state(AddAdminState.waiting_for_id)

@router.message(AddAdminState.waiting_for_id)
async def process_add_admin(message: types.Message, state: FSMContext):
    new_id = None
    if message.text:
        try:
            new_id = int(message.text.strip())
        except ValueError:
            pass
    
    if not new_id:
        await message.answer("Iltimos, to'g'ri raqamli ID yuboring.")
        return

    new_admin = Admin(user_id=new_id)
    db.add(new_admin)
    db.commit()
    
    await message.answer(f"✅ Yangi admin qo'shildi: <code>{new_id}</code>", parse_mode="HTML")
    await state.clear()

# --- ADMINLAR RO'YXATI VA O'CHIRISH ---
@router.message(F.text == "📋 Adminlar ro'yxati")
async def cmd_list_admins(message: types.Message):
    if not is_admin(message.from_user.id): return
    
    admins = db.query(Admin).all()
    if not admins:
        await message.answer("📭 Qo'shimcha adminlar yo'q.")
        return

    text = "📋 <b>Qo'shilgan Adminlar:</b>\n\n"
    buttons = []
    for admin in admins:
        text += f"👤 ID: <code>{admin.user_id}</code>\n"
        buttons.append([InlineKeyboardButton(text=f"❌ O'chirish: {admin.user_id}", callback_data=f"del_admin_{admin.id}")])
    
    kb = InlineKeyboardMarkup(inline_keyboard=buttons)
    await message.answer(text, reply_markup=kb, parse_mode="HTML")

@router.callback_query(F.data.startswith("del_admin_"))
async def process_delete_admin(callback: types.CallbackQuery):
    admin_db_id = int(callback.data.split("_")[2])
    admin = db.query(Admin).filter(Admin.id == admin_db_id).first()
    
    if admin:
        db.delete(admin)
        db.commit()
        await callback.answer(f"✅ Admin o'chirildi!", show_alert=True)
        await callback.message.delete()
    else:
        await callback.answer("❌ Admin topilmadi.", show_alert=True)