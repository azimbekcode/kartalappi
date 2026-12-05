import logging
from aiogram import Bot
from aiogram.enums import ChatMemberStatus
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError

logger = logging.getLogger(__name__)

SUBSCRIBED_STATUSES = {
    ChatMemberStatus.MEMBER,
    ChatMemberStatus.ADMINISTRATOR,
    ChatMemberStatus.CREATOR,
}


async def check_subscription_status(
    bot: Bot, channel_id: int, user_id: int
) -> tuple[bool, str | None]:
    """Foydalanuvchi majburiy kanalga a'zo ekanligini tekshiradi.

    Qaytaradi: (subscribed, error_message)
    """
    try:
        member = await bot.get_chat_member(chat_id=channel_id, user_id=user_id)
        return member.status in SUBSCRIBED_STATUSES, None
    except (TelegramBadRequest, TelegramForbiddenError) as exc:
        logger.warning(
            "Kanal a'zoligini tekshirishda xatolik (channel_id=%s, user_id=%s): %s. "
            "Bot kanalda admin ekanligiga ishonch hosil qiling.",
            channel_id,
            user_id,
            exc,
        )
        return False, str(exc)


async def is_user_subscribed(bot: Bot, channel_id: int, user_id: int) -> bool:
    """Foydalanuvchi majburiy kanalga a'zo ekanligini tekshiradi."""
    subscribed, _ = await check_subscription_status(bot, channel_id, user_id)
    return subscribed
