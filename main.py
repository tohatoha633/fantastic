import asyncio
import logging
from aiogram import Bot, Dispatcher
from config import BOT_TOKEN
from database import init_db
import handlers_admin
import handlers_user

# Loglarni yoqish
logging.basicConfig(level=logging.INFO)

async def main():
    # Bazani ishga tushirish
    init_db()
    print("✅ Baza ulandi.")

    bot = Bot(token=BOT_TOKEN)
    dp = Dispatcher()

    # Routerlarni ulash
    dp.include_router(handlers_admin.router)
    dp.include_router(handlers_user.router)

    print("🚀 Bot ishga tushdi! Ani Dreams Online.")
    await dp.start_polling(bot)

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("Bot to'xtatildi.")