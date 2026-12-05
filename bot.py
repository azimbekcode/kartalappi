import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage

from config import load_config
from database import Database
from handlers import admin, game, menu, registration
from middlewares import SubscriptionMiddleware


async def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )
    logger = logging.getLogger(__name__)

    config = load_config()
    db = Database(config.db_path)
    await db.init()

    bot = Bot(
        token=config.bot_token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    dp = Dispatcher(storage=MemoryStorage())

    sub_middleware = SubscriptionMiddleware(config)
    dp.message.middleware(sub_middleware)
    dp.callback_query.middleware(sub_middleware)

    dp.include_router(registration.router)
    dp.include_router(admin.router)
    dp.include_router(game.router)
    dp.include_router(menu.router)

    logger.info("Bot ishga tushmoqda: @%s", config.bot_username)
    await bot.delete_webhook(drop_pending_updates=True)
    await dp.start_polling(
        bot,
        allowed_updates=["message", "callback_query", "chat_member"],
        db=db,
        config=config,
    )


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
