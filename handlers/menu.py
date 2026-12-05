import html
from aiogram import Bot, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import Message

from config import Config
from database import Database
from game_logic import format_money
from handlers.game import handle_host_number_input, on_start_game_menu
from handlers.registration import _start_or_resume_flow
from keyboards import build_main_menu_keyboard, referral_share_keyboard

router = Router(name="menu")


async def _ensure_registered(
    message: Message,
    state: FSMContext,
    db: Database,
    config: Config,
) -> dict | None:
    if message.from_user is None:
        return None
    user = await db.get_user(message.from_user.id)
    if not user or user["is_registered"] != 1:
        await _start_or_resume_flow(
            message, state, db, message.from_user.id, config
        )
        return None
    return user


async def _send_profile(message: Message, user: dict, db: Database, config: Config) -> None:
    is_admin = user["user_id"] in config.admin_ids
    ref_count = await db.get_referral_count(user["user_id"])
    gstats = await db.get_user_game_stats(user["user_id"])
    username_text = f"@{user['username']}" if user.get("username") else "Mavjud emas"
    reg_date = (user.get("registered_at") or user["created_at"])[:10]

    await message.answer(
        "👤 <b>Sizning ma'lumotlaringiz:</b>\n\n"
        f"• <b>Ism-familiya:</b> {html.escape(user['full_name'] or '-')}\n"
        f"• <b>Telefon raqam:</b> <code>{html.escape(user['phone'] or '-')}</code>\n"
        f"• <b>Username:</b> {html.escape(username_text)}\n"
        f"• <b>Telegram ID:</b> <code>{user['user_id']}</code>\n"
        f"• <b>Taklif qilgan do'stlar:</b> {ref_count} ta\n"
        f"• <b>O'yinlar:</b> {gstats['games_played']} ta (Yutgan: {gstats['wins']}, Yutqazgan: {gstats['losses']})\n"
        f"• <b>Ro'yxatdan o'tgan sana:</b> {reg_date}",
        reply_markup=await build_main_menu_keyboard(db, is_admin=is_admin),
    )


async def _send_referrals(message: Message, user: dict, db: Database, config: Config) -> None:
    ref_count = await db.get_referral_count(user["user_id"])
    ref_link = f"https://t.me/{config.bot_username}?start={user['user_id']}"

    await message.answer(
        "👥 <b>Referal tizimi</b>\n\n"
        f"Sizning taklif qilgan do'stlaringiz soni: <b>{ref_count} ta</b>\n\n"
        "Do'stlaringizni taklif qilish uchun shaxsiy havolangiz:\n"
        f"<code>{ref_link}</code>\n\n"
        "<i>Havola orqali kirib, kanalga a'zo bo'lgan va ro'yxatdan o'tgan har bir do'stingiz referal sifatida hisoblanadi.</i>",
        reply_markup=referral_share_keyboard(ref_link),
    )


async def _send_about(message: Message, user: dict, db: Database, config: Config) -> None:
    is_admin = user["user_id"] in config.admin_ids
    template = await db.get_setting("msg_about")
    try:
        text = template.format(
            bot_username=config.bot_username,
            channel_username=config.channel_username,
        )
    except Exception:
        text = template

    await message.answer(
        text,
        reply_markup=await build_main_menu_keyboard(db, is_admin=is_admin),
    )


async def _send_stats(message: Message, user: dict, db: Database, config: Config) -> None:
    is_admin = user["user_id"] in config.admin_ids
    stats = await db.get_stats()
    my_refs = await db.get_referral_count(user["user_id"])
    gstats = await db.get_user_game_stats(user["user_id"])

    await message.answer(
        "📊 <b>Bot va shaxsiy statistika</b>\n\n"
        "🌐 <b>Umumiy bot statistikasi:</b>\n"
        f"• <b>Jami foydalanuvchilar:</b> {stats['total_started']} ta\n"
        f"• <b>Ro'yxatdan o'tganlar:</b> {stats['total_registered']} ta\n"
        f"• <b>Bugun ro'yxatdan o'tganlar:</b> {stats['today_registered']} ta\n"
        f"• <b>Jami referallar:</b> {stats['total_referrals']} ta\n\n"
        "🎮 <b>Sizning o'yin statistikangiz:</b>\n"
        f"• <b>Ishtirok etgan o'yinlar:</b> {gstats['games_played']} ta\n"
        f"• <b>Yutgan o'yinlar:</b> {gstats['wins']} ta (+{format_money(gstats['total_won'])})\n"
        f"• <b>Yutqazgan o'yinlar:</b> {gstats['losses']} ta (-{format_money(gstats['total_lost'])})\n"
        f"• <b>Sizning referallaringiz:</b> {my_refs} ta",
        reply_markup=await build_main_menu_keyboard(db, is_admin=is_admin),
    )


@router.message()
async def on_menu_or_fallback(
    message: Message,
    state: FSMContext,
    bot: Bot,
    db: Database,
    config: Config,
) -> None:
    user = await _ensure_registered(message, state, db, config)
    if not user:
        return

    is_admin = user["user_id"] in config.admin_ids
    text = (message.text or "").strip()

    if text == await db.get_setting("btn_profile"):
        await _send_profile(message, user, db, config)
        return

    if text == await db.get_setting("btn_referrals") and await db.get_setting("feat_referrals") == "1":
        await _send_referrals(message, user, db, config)
        return

    if text == await db.get_setting("btn_about"):
        await _send_about(message, user, db, config)
        return

    if text == await db.get_setting("btn_stats") and await db.get_setting("feat_stats") == "1":
        await _send_stats(message, user, db, config)
        return

    if text == await db.get_setting("btn_start_game") and await db.get_setting("feat_game") == "1":
        await on_start_game_menu(message, state, db, config)
        return

    custom_func = await db.get_custom_function_by_title(text)
    if custom_func:
        await message.answer(
            custom_func["response_text"],
            reply_markup=await build_main_menu_keyboard(db, is_admin=is_admin),
        )
        return

    if await handle_host_number_input(message, bot, db):
        return

    await message.answer(
        "Quyidagi menyudan kerakli tugmani tanlang:",
        reply_markup=await build_main_menu_keyboard(db, is_admin=is_admin),
    )
