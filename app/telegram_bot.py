from aiogram import Bot, Dispatcher
from aiogram.filters import CommandStart
from aiogram.types import Message

def create_dispatcher():
    dp = Dispatcher()
    @dp.message(CommandStart())
    async def start(message: Message):
        await message.answer(
            "<b>FOOTBALL INTELLIGENCE</b>\\nСистема подключена. Мониторинг футбольного рынка 1X2.",
            parse_mode="HTML"
        )
    return dp

async def run_bot(token: str):
    bot = Bot(token=token)
    try:
        await create_dispatcher().start_polling(bot)
    finally:
        await bot.session.close()
