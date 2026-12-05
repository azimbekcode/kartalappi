import html
import logging
from typing import Optional

from aiogram import Bot, F, Router
from aiogram.enums import ChatMemberStatus
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError
from aiogram.filters import CommandObject, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, ChatMemberUpdated, Message, ReplyKeyboardRemove

from config import Config
from database import Database
from keyboards import build_main_menu_keyboard, phone_keyboard, subscription_keyboard
from middlewares import SUBSCRIPTION_REQUIRED_TEXT
from utils import SUBSCRIBED_STATUSES, check_subscription_status, is_user_subscribed

logger = logging.getLogger(__name__)
router = Router(name="registration")


class RegistrationState(StatesGroup):
    waiting_for_full_name = State()
    waiting_for_phone = State()


async def _start_or_resume_flow(
    message: Message,
    state: FSMContext,
    db: Database,
    user_id: int,
    config: Optional[Config] = None,
) -> None:
    user = await db.get_user(user_id)
    if user and user["is_registered"] == 1:
        await state.clear()
        pending_game = user.get("pending_game")
        if pending_game and config is not None:
            await db.set_pending_game(user_id, None)
            from handlers.game import prompt_join_game

            await prompt_join_game(message, state, db, config, user_id, pending_game)
            return

        name = html.escape(user["full_name"] or "Foydalanuvchi")
        is_admin = config is not None and user_id in config.admin_ids
        welcome_tpl = await db.get_setting("msg_welcome")
        try:
            welcome_text = welcome_tpl.format(name=name)
        except Exception:
            welcome_text = welcome_tpl

        await message.answer(
            welcome_text,
            reply_markup=await build_main_menu_keyboard(db, is_admin=is_admin),
        )
        return

    await state.set_state(RegistrationState.waiting_for_full_name)
    await message.answer(
        "📝 <b>Ro'yxatdan o'tish</b>\n\n"
        "Iltimos, ism va familiyangizni kiriting (masalan: <i>Ali Valiyev</i>):",
        reply_markup=ReplyKeyboardRemove(),
    )


@router.message(CommandStart())
async def cmd_start(
    message: Message,
    command: CommandObject,
    state: FSMContext,
    bot: Bot,
    db: Database,
    config: Config,
) -> None:
    if message.from_user is None:
        return

    referred_by: Optional[int] = None
    pending_game: Optional[str] = None
    if command.args:
        arg = command.args.strip()
        if arg.isdigit():
            referred_by = int(arg)
        elif arg.startswith("game_") and len(arg) > 5:
            pending_game = arg[5:]

    await db.upsert_user_start(
        user_id=message.from_user.id,
        username=message.from_user.username,
        referred_by=referred_by,
    )
    if pending_game:
        await db.set_pending_game(message.from_user.id, pending_game)

    subscribed = await is_user_subscribed(
        bot, config.channel_id, message.from_user.id
    )
    if not subscribed:
        await state.clear()
        sub_text = await db.get_setting("msg_sub_required")
        await message.answer(
            f"👋 Assalomu alaykum!\n\n{sub_text}",
            reply_markup=subscription_keyboard(config.channel_url),
        )
        return

    await _start_or_resume_flow(message, state, db, message.from_user.id, config)


@router.callback_query(F.data == "check_subscription")
async def on_check_subscription(
    callback: CallbackQuery,
    state: FSMContext,
    bot: Bot,
    db: Database,
    config: Config,
) -> None:
    subscribed, error = await check_subscription_status(
        bot, config.channel_id, callback.from_user.id
    )
    if error:
        await callback.answer(
            "⚠️ Bot kanalda administrator emas! Avval @Lappi2026_bot ni kanalga admin qiling.",
            show_alert=True,
        )
        return

    if not subscribed:
        await callback.answer(
            "❌ Siz hali kanalga a'zo bo'lmadingiz! Avval kanalga qo'shiling.",
            show_alert=True,
        )
        return

    await callback.answer("✅ Obuna tasdiqlandi!")
    if callback.message:
        try:
            await callback.message.delete()
        except TelegramBadRequest:
            pass
        await _start_or_resume_flow(
            callback.message, state, db, callback.from_user.id, config
        )


@router.message(RegistrationState.waiting_for_full_name, F.text)
async def on_full_name_entered(message: Message, state: FSMContext) -> None:
    full_name = message.text.strip()
    if full_name.startswith("/") or len(full_name) < 3 or len(full_name) > 100:
        await message.answer(
            "⚠️ Iltimos, to'g'ri ism va familiya kiriting (kamida 3 ta belgi).\n"
            "Masalan: <i>Ali Valiyev</i>"
        )
        return

    await state.update_data(full_name=full_name)
    await state.set_state(RegistrationState.waiting_for_phone)
    await message.answer(
        "📱 Endi telefon raqamingizni tasdiqlang.\n\n"
        "Pastdagi <b>📱 Telefon raqamni yuborish</b> tugmasini bosing:",
        reply_markup=phone_keyboard(),
    )


@router.message(RegistrationState.waiting_for_full_name)
async def on_full_name_invalid(message: Message) -> None:
    await message.answer("⚠️ Iltimos, ism va familiyangizni matn ko'rinishida yuboring.")


@router.message(RegistrationState.waiting_for_phone, F.contact)
async def on_phone_received(
    message: Message,
    state: FSMContext,
    bot: Bot,
    db: Database,
    config: Config,
) -> None:
    if message.from_user is None or message.contact is None:
        return

    if message.contact.user_id != message.from_user.id:
        await message.answer(
            "⚠️ Iltimos, faqat o'zingizning telefon raqamingizni tugma orqali yuboring!",
            reply_markup=phone_keyboard(),
        )
        return

    phone = message.contact.phone_number
    if not phone.startswith("+"):
        phone = f"+{phone}"

    data = await state.get_data()
    full_name = data.get("full_name")
    if not full_name:
        await state.set_state(RegistrationState.waiting_for_full_name)
        await message.answer(
            "⚠️ Ma'lumot topilmadi. Iltimos, ism va familiyangizni qaytadan kiriting:",
            reply_markup=ReplyKeyboardRemove(),
        )
        return

    await db.complete_registration(
        user_id=message.from_user.id,
        full_name=full_name,
        phone=phone,
    )
    await state.clear()

    user = await db.get_user(message.from_user.id)
    if user and user.get("referred_by"):
        try:
            await bot.send_message(
                chat_id=user["referred_by"],
                text=(
                    f"🎉 Tabriklaymiz! Sizning referal havolangiz orqali "
                    f"<b>{html.escape(full_name)}</b> ro'yxatdan o'tdi!"
                ),
            )
        except (TelegramBadRequest, TelegramForbiddenError):
            pass

    await message.answer(
        "✅ <b>Tabriklaymiz, ro'yxatdan muvaffaqiyatli o'tdingiz!</b>\n\n"
        "Quyidagi menyudan kerakli bo'limni tanlang:",
        reply_markup=await build_main_menu_keyboard(
            db, is_admin=message.from_user.id in config.admin_ids
        ),
    )

    if user and user.get("pending_game"):
        pending_game = user["pending_game"]
        await db.set_pending_game(message.from_user.id, None)
        from handlers.game import prompt_join_game

        await prompt_join_game(
            message, state, db, config, message.from_user.id, pending_game
        )


@router.message(RegistrationState.waiting_for_phone)
async def on_phone_invalid(message: Message) -> None:
    await message.answer(
        "⚠️ Raqamni qo'lda yozmang. Pastdagi <b>📱 Telefon raqamni yuborish</b> tugmasini bosing:",
        reply_markup=phone_keyboard(),
    )


@router.chat_member()
async def on_channel_member_update(
    event: ChatMemberUpdated,
    bot: Bot,
    config: Config,
) -> None:
    """Foydalanuvchi majburiy kanaldan chiqib ketganda darhol xabar yuboradi."""
    if event.chat.id != config.channel_id:
        return

    old_status = event.old_chat_member.status
    new_status = event.new_chat_member.status

    left_statuses = {ChatMemberStatus.LEFT, ChatMemberStatus.KICKED}
    if old_status in SUBSCRIBED_STATUSES and new_status in left_statuses:
        target_user_id = event.new_chat_member.user.id
        try:
            await bot.send_message(
                chat_id=target_user_id,
                text=(
                    f"⚠️ <b>Diqqat!</b> Siz majburiy kanaldan (@{config.channel_username}) chiqib ketdingiz.\n\n"
                    "Botdan foydalanishni davom ettirish uchun kanalga qayta qo'shiling:"
                ),
                reply_markup=subscription_keyboard(config.channel_url),
            )
        except (TelegramBadRequest, TelegramForbiddenError) as exc:
            logger.debug(
                "Kanaldan chiqqan foydalanuvchiga (%s) xabar yuborib bo'lmadi: %s",
                target_user_id,
                exc,
            )
