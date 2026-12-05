from typing import Any, Awaitable, Callable, Dict
from aiogram import BaseMiddleware, Bot
from aiogram.types import CallbackQuery, Message, TelegramObject

from config import Config
from keyboards import subscription_keyboard
from utils import is_user_subscribed


SUBSCRIPTION_REQUIRED_TEXT = (
    "🔒 Botdan foydalanish uchun avval majburiy kanalimizga a'zo bo'ling.\n\n"
    "Kanalga a'zo bo'lgach, <b>✅ Tekshirish</b> tugmasini bosing:"
)


class SubscriptionMiddleware(BaseMiddleware):
    """Har bir xabar va tugma bosilishida kanalga a'zolikni tekshiradi."""

    def __init__(self, config: Config) -> None:
        self.config = config

    async def __call__(
        self,
        handler: Callable[[TelegramObject, Dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: Dict[str, Any],
    ) -> Any:
        bot: Bot = data["bot"]

        db = data.get("db")
        sub_text = (
            await db.get_setting("msg_sub_required")
            if db is not None
            else SUBSCRIPTION_REQUIRED_TEXT
        )

        if isinstance(event, Message):
            # /start buyrug'i o'z ichida referal ID ni saqlab, keyin obunani tekshiradi
            if event.text and event.text.startswith("/start"):
                return await handler(event, data)

            if event.from_user is None:
                return None

            subscribed = await is_user_subscribed(
                bot, self.config.channel_id, event.from_user.id
            )
            if not subscribed:
                await event.answer(
                    sub_text,
                    reply_markup=subscription_keyboard(self.config.channel_url),
                )
                return None

        elif isinstance(event, CallbackQuery):
            if event.data == "check_subscription":
                return await handler(event, data)

            subscribed = await is_user_subscribed(
                bot, self.config.channel_id, event.from_user.id
            )
            if not subscribed:
                await event.answer(
                    "Kanalga a'zo bo'lmagansiz!",
                    show_alert=True,
                )
                if event.message:
                    await event.message.answer(
                        sub_text,
                        reply_markup=subscription_keyboard(self.config.channel_url),
                    )
                return None

        return await handler(event, data)
