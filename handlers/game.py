import html
import logging
from typing import Any

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message

from config import Config
from database import Database
from game_logic import (
    card_has_number,
    check_winning_row,
    format_money,
    generate_lotto_card,
    render_card_text,
)
from keyboards import (
    BTN_START_GAME,
    build_main_menu_keyboard,
    host_active_keyboard,
    host_lobby_keyboard,
    lotto_card_keyboard,
    min_bet_keyboard,
    player_bet_keyboard,
    round_choice_keyboard,
)

logger = logging.getLogger(__name__)
router = Router(name="game")


class GameState(StatesGroup):
    waiting_for_bet_amount = State()


def _render_host_lobby_text(
    game: dict[str, Any],
    players: list[dict[str, Any]],
    bot_username: str,
) -> str:
    join_link = f"https://t.me/{bot_username}?start=game_{game['code']}"
    total_pot = sum(p["bet_amount"] for p in players)

    lines = [
        f"🎲 <b>O'yin xonasi (Kod: <code>{game['code']}</code>)</b>\n",
        f"💰 <b>Minimal tikish:</b> {format_money(game['min_bet'])}",
        f"👥 <b>O'yinchilar soni:</b> {len(players)} ta",
        f"🏦 <b>Umumiy bank:</b> {format_money(total_pot)}\n",
        f"🔗 <b>Qo'shilish havolasi:</b>\n<code>{join_link}</code>\n",
    ]

    if players:
        lines.append("<b>Qo'shilgan o'yinchilar:</b>")
        for idx, p in enumerate(players, start=1):
            name = html.escape(p.get("full_name") or "O'yinchi")
            lines.append(f"{idx}. {name} — {format_money(p['bet_amount'])}")
        lines.append("\n✅ O'yinni boshlash uchun pastdagi tugmani bosing.")
    else:
        lines.append(
            "⏳ <i>Kamida 1 ta o'yinchi havola orqali qo'shilgandan keyin o'yinni boshlashingiz mumkin.</i>"
        )

    return "\n".join(lines)


async def prompt_join_game(
    message: Message,
    state: FSMContext,
    db: Database,
    config: Config,
    user_id: int,
    game_code: str,
) -> None:
    """Foydalanuvchiga o'yinga qo'shilish va summa kiritish oynasini ko'rsatadi."""
    game = await db.get_game_by_code(game_code)
    menu_kb = await build_main_menu_keyboard(
        db, is_admin=user_id in config.admin_ids
    )
    if not game or game["status"] in ("finished", "cancelled"):
        await message.answer(
            "❌ Bu o'yin topilmadi yoki allaqachon yakunlangan.",
            reply_markup=menu_kb,
        )
        return

    if game["host_id"] == user_id:
        players = await db.get_game_players(game["id"])
        join_link = f"https://t.me/{config.bot_username}?start=game_{game['code']}"
        if game["status"] == "waiting":
            await message.answer(
                _render_host_lobby_text(game, players, config.bot_username),
                reply_markup=host_lobby_keyboard(game["code"], join_link, len(players)),
            )
        else:
            await message.answer(
                "🎮 Siz bu o'yinning boshlovchisisiz! 1 dan 100 gacha raqam kiriting:",
                reply_markup=host_active_keyboard(game["code"]),
            )
        return

    existing = await db.get_game_player(game["id"], user_id)
    if existing:
        if game["status"] == "waiting":
            await message.answer(
                f"✅ Siz allaqachon ushbu o'yinga qo'shilgansiz!\n"
                f"💰 Tikilgan summa: <b>{format_money(existing['bet_amount'])}</b>\n\n"
                "⏳ Boshlovchi o'yinni boshlashini kuting.",
                reply_markup=menu_kb,
            )
        else:
            await message.answer(
                "🎲 Sizning joriy o'yin kartangiz:",
                reply_markup=lotto_card_keyboard(
                    game["code"], existing["card"], existing["marked"]
                ),
            )
        return

    if game["status"] != "waiting":
        await message.answer(
            "⚠️ Kechirasiz, bu o'yin allaqachon boshlanib ketgan.",
            reply_markup=menu_kb,
        )
        return

    host = await db.get_user(game["host_id"])
    host_name = html.escape((host or {}).get("full_name") or "Boshlovchi")

    await state.set_state(GameState.waiting_for_bet_amount)
    await state.update_data(joining_game_code=game_code)

    await message.answer(
        f"🎲 <b>O'yinga taklif!</b>\n\n"
        f"👤 <b>Boshlovchi:</b> {host_name}\n"
        f"💰 <b>Minimal summa:</b> {format_money(game['min_bet'])}\n\n"
        "O'yinga qo'shilish uchun tikmoqchi bo'lgan summangizni tanlang "
        "yoki qo'lda yozib yuboring (masalan: <code>25000</code>):",
        reply_markup=player_bet_keyboard(game_code, game["min_bet"]),
    )


async def _finalize_player_join(
    target_message: Message,
    state: FSMContext,
    bot: Bot,
    db: Database,
    config: Config,
    user_id: int,
    game_code: str,
    amount: int,
) -> None:
    game = await db.get_game_by_code(game_code)
    menu_kb = await build_main_menu_keyboard(
        db, is_admin=user_id in config.admin_ids
    )
    if not game or game["status"] != "waiting":
        await state.clear()
        await target_message.answer(
            "⚠️ Bu o'yin allaqachon boshlangan yoki bekor qilingan.",
            reply_markup=menu_kb,
        )
        return

    if amount < game["min_bet"]:
        await target_message.answer(
            f"⚠️ Tikish summasi kamida <b>{format_money(game['min_bet'])}</b> bo'lishi kerak!"
        )
        return

    existing = await db.get_game_player(game["id"], user_id)
    if existing:
        await state.clear()
        await target_message.answer(
            "✅ Siz allaqachon bu o'yinga qo'shilgansiz!",
            reply_markup=menu_kb,
        )
        return

    card = generate_lotto_card()
    player = await db.add_player_to_game(game["id"], user_id, amount, card)
    await state.clear()

    await target_message.answer(
        f"✅ <b>O'yinga muvaffaqiyatli qo'shildingiz!</b>\n\n"
        f"💰 <b>Tikilgan summa:</b> {format_money(amount)}\n"
        "⏳ Boshlovchi o'yinni boshlaganda sizga 9x3 o'yin kartangiz yuboriladi.",
        reply_markup=menu_kb,
    )

    players = await db.get_game_players(game["id"])
    join_link = f"https://t.me/{config.bot_username}?start=game_{game['code']}"
    player_name = html.escape(player.get("full_name") or "Yangi o'yinchi")
    uname = f" (@{player['username']})" if player.get("username") else ""
    try:
        await bot.send_message(
            chat_id=game["host_id"],
            text=(
                f"👤 <b>{player_name}</b>{html.escape(uname)} o'yinga qo'shildi! "
                f"(Summa: <b>{format_money(amount)}</b>)\n\n"
                + _render_host_lobby_text(game, players, config.bot_username)
            ),
            reply_markup=host_lobby_keyboard(game["code"], join_link, len(players)),
        )
    except (TelegramBadRequest, TelegramForbiddenError) as exc:
        logger.debug("Boshlovchiga xabar yuborishda xatolik: %s", exc)


@router.message(F.text == BTN_START_GAME)
async def on_start_game_menu(
    message: Message,
    state: FSMContext,
    db: Database,
    config: Config,
) -> None:
    if message.from_user is None:
        return

    user = await db.get_user(message.from_user.id)
    if not user or user["is_registered"] != 1:
        await message.answer("⚠️ Avval /start bosib ro'yxatdan o'ting.")
        return

    await state.clear()
    open_game = await db.get_host_open_game(message.from_user.id)
    if open_game:
        players = await db.get_game_players(open_game["id"])
        join_link = f"https://t.me/{config.bot_username}?start=game_{open_game['code']}"
        if open_game["status"] == "waiting":
            await message.answer(
                "ℹ️ Sizda hozirda ochiq o'yin mavjud:\n\n"
                + _render_host_lobby_text(open_game, players, config.bot_username),
                reply_markup=host_lobby_keyboard(
                    open_game["code"], join_link, len(players)
                ),
            )
        else:
            await message.answer(
                "🎮 Sizda hozir faol o'yin ketmoqda! 1 dan 100 gacha raqam kiriting:",
                reply_markup=host_active_keyboard(open_game["code"]),
            )
        return

    await message.answer(
        "🎮 <b>Yangi o'yin yaratish</b>\n\n"
        "O'yinchilar kamida qancha summa tikishini belgilang:",
        reply_markup=min_bet_keyboard(),
    )


@router.callback_query(F.data == "game_create_cancel")
async def on_game_create_cancel(callback: CallbackQuery) -> None:
    await callback.answer("Bekor qilindi")
    if callback.message:
        await callback.message.edit_text("❌ O'yin yaratish bekor qilindi.")


@router.callback_query(F.data == "game_join_cancel")
async def on_game_join_cancel(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await callback.answer("Bekor qilindi")
    if callback.message:
        await callback.message.edit_text("❌ O'yinga qo'shilish bekor qilindi.")


@router.callback_query(F.data.startswith("game_minbet:"))
async def on_min_bet_selected(
    callback: CallbackQuery,
    db: Database,
    config: Config,
) -> None:
    amount = int(callback.data.split(":")[1])
    existing = await db.get_host_open_game(callback.from_user.id)
    if existing:
        await callback.answer("Sizda allaqachon faol o'yin bor!", show_alert=True)
        return

    game = await db.create_game(host_id=callback.from_user.id, min_bet=amount)
    join_link = f"https://t.me/{config.bot_username}?start=game_{game['code']}"

    await callback.answer("✅ O'yin yaratildi!")
    if callback.message:
        await callback.message.edit_text(
            _render_host_lobby_text(game, [], config.bot_username),
            reply_markup=host_lobby_keyboard(game["code"], join_link, 0),
        )


@router.callback_query(F.data.startswith("game_refresh:"))
async def on_game_refresh(
    callback: CallbackQuery,
    db: Database,
    config: Config,
) -> None:
    code = callback.data.split(":")[1]
    game = await db.get_game_by_code(code)
    if not game or game["host_id"] != callback.from_user.id:
        await callback.answer("O'yin topilmadi.", show_alert=True)
        return

    players = await db.get_game_players(game["id"])
    join_link = f"https://t.me/{config.bot_username}?start=game_{game['code']}"
    await callback.answer("Yangilandi")
    if callback.message:
        try:
            await callback.message.edit_text(
                _render_host_lobby_text(game, players, config.bot_username),
                reply_markup=host_lobby_keyboard(game["code"], join_link, len(players)),
            )
        except TelegramBadRequest:
            pass


@router.callback_query(F.data.startswith("game_cancel:"))
async def on_game_cancel(
    callback: CallbackQuery,
    bot: Bot,
    db: Database,
) -> None:
    code = callback.data.split(":")[1]
    game = await db.get_game_by_code(code)
    if not game or game["host_id"] != callback.from_user.id:
        await callback.answer("Ruxsat yo'q.", show_alert=True)
        return

    if game["status"] in ("finished", "cancelled"):
        await callback.answer("O'yin allaqachon yakunlangan.", show_alert=True)
        return

    await db.cancel_game(game["id"])
    players = await db.get_game_players(game["id"])

    await callback.answer("O'yin bekor qilindi")
    if callback.message:
        await callback.message.edit_text("🛑 O'yin boshlovchi tomonidan to'xtatildi.")

    for p in players:
        try:
            await bot.send_message(
                chat_id=p["user_id"],
                text=f"🛑 O'yin (Kod: <code>{code}</code>) boshlovchi tomonidan to'xtatildi.",
            )
        except (TelegramBadRequest, TelegramForbiddenError):
            pass


@router.callback_query(F.data.startswith("game_bet:"))
async def on_player_bet_button(
    callback: CallbackQuery,
    state: FSMContext,
    bot: Bot,
    db: Database,
    config: Config,
) -> None:
    _, code, amount_str = callback.data.split(":")
    amount = int(amount_str)
    await callback.answer()
    if callback.message:
        try:
            await callback.message.delete()
        except TelegramBadRequest:
            pass
        await _finalize_player_join(
            callback.message,
            state,
            bot,
            db,
            config,
            callback.from_user.id,
            code,
            amount,
        )


@router.message(GameState.waiting_for_bet_amount, F.text)
async def on_player_bet_text(
    message: Message,
    state: FSMContext,
    bot: Bot,
    db: Database,
    config: Config,
) -> None:
    if message.from_user is None:
        return
    raw = message.text.strip().replace(" ", "")
    if not raw.isdigit():
        await message.answer("⚠️ Iltimos, summani faqat raqam bilan kiriting (masalan: 20000):")
        return

    data = await state.get_data()
    code = data.get("joining_game_code")
    if not code:
        await state.clear()
        return

    await _finalize_player_join(
        message,
        state,
        bot,
        db,
        config,
        message.from_user.id,
        code,
        int(raw),
    )


@router.callback_query(F.data.startswith("game_start:"))
async def on_host_start_game(
    callback: CallbackQuery,
    bot: Bot,
    db: Database,
) -> None:
    code = callback.data.split(":")[1]
    game = await db.get_game_by_code(code)
    if not game or game["host_id"] != callback.from_user.id:
        await callback.answer("Ruxsat yo'q.", show_alert=True)
        return

    if game["status"] != "waiting":
        await callback.answer("O'yin allaqachon boshlangan!", show_alert=True)
        return

    players = await db.get_game_players(game["id"])
    if len(players) < 1:
        await callback.answer(
            "Kamida 1 ta o'yinchi qo'shilishi kerak!", show_alert=True
        )
        return

    await db.start_game(game["id"])
    total_pot = sum(p["bet_amount"] for p in players)

    for p in players:
        try:
            sent = await bot.send_message(
                chat_id=p["user_id"],
                text=(
                    f"🎲 <b>O'yin boshlandi!</b>\n"
                    f"💰 Umumiy bank: <b>{format_money(total_pot)}</b>\n\n"
                    "Mana sizning 9x3 o'yin kartangiz (har qatorda 5 ta, jami 15 ta raqam):\n"
                    + render_card_text(p["card"], p["marked"])
                    + "\n⏳ Boshlovchi raqam tanlashini kuting..."
                ),
            )
            await db.set_player_card_message_id(game["id"], p["user_id"], sent.message_id)
        except (TelegramBadRequest, TelegramForbiddenError) as exc:
            logger.warning("O'yinchiga (%s) karta yuborilmadi: %s", p["user_id"], exc)

    await callback.answer("🚀 O'yin boshlandi!")
    if callback.message:
        await callback.message.edit_text(
            f"🎮 <b>O'yin boshlandi!</b>\n"
            f"👥 O'yinchilar: {len(players)} ta | 💰 Bank: <b>{format_money(total_pot)}</b>\n\n"
            "Endi <b>1 dan 100 gacha</b> istalgan raqamni yozib yuboring:",
            reply_markup=host_active_keyboard(code, waiting_round=False),
        )


async def _maybe_advance_round(
    bot: Bot,
    db: Database,
    game: dict[str, Any],
) -> None:
    """Agar barcha o'yinchilar joriy raqamga javob bergan bo'lsa, boshlovchiga yangi raqam tanlashga ruxsat beradi."""
    if game["status"] != "active" or game["current_number"] is None:
        return

    players = await db.get_game_players(game["id"])
    responses = set(game["round_responses"])
    if len(responses) < len(players):
        return

    prev_num = game["current_number"]
    await db.clear_current_number(game["id"])
    try:
        await bot.send_message(
            chat_id=game["host_id"],
            text=(
                f"✅ Barcha o'yinchilar ({len(players)}/{len(players)}) "
                f"<b>{prev_num}</b> raqamiga javob berdi!\n\n"
                "Endi yangi raqam tanlang (1-100):"
            ),
            reply_markup=host_active_keyboard(game["code"], waiting_round=False),
        )
    except (TelegramBadRequest, TelegramForbiddenError):
        pass


@router.callback_query(F.data.startswith("game_skip_round:"))
async def on_skip_round(
    callback: CallbackQuery,
    db: Database,
) -> None:
    code = callback.data.split(":")[1]
    game = await db.get_game_by_code(code)
    if not game or game["host_id"] != callback.from_user.id:
        await callback.answer("Ruxsat yo'q.", show_alert=True)
        return
    if game["status"] != "active":
        await callback.answer("O'yin faol emas.", show_alert=True)
        return

    await db.clear_current_number(game["id"])
    await callback.answer("⏩ Keyingi raqamga o'tildi")
    if callback.message:
        await callback.message.edit_text(
            "⏩ Joriy raund o'tkazib yuborildi.\n\nEndi yangi raqam tanlang (1-100):",
            reply_markup=host_active_keyboard(code, waiting_round=False),
        )


@router.callback_query(F.data.startswith("round_no:"))
async def on_round_no(
    callback: CallbackQuery,
    bot: Bot,
    db: Database,
) -> None:
    code = callback.data.split(":")[1]
    game = await db.get_game_by_code(code)
    if not game or game["status"] != "active" or game["current_number"] is None:
        await callback.answer("Bu raund yakunlangan.", show_alert=True)
        return

    player = await db.get_game_player(game["id"], callback.from_user.id)
    if not player:
        await callback.answer("Siz bu o'yin ishtirokchisi emassiz.", show_alert=True)
        return

    current_num = game["current_number"]
    if callback.from_user.id in game["round_responses"]:
        await callback.answer("Siz bu raqamga allaqachon javob bergansiz.")
        return

    if card_has_number(player["card"], current_num) and current_num not in player["marked"]:
        await callback.answer(
            f"⚠️ Kartangizda {current_num} raqami bor ekan! '✅ Bor' tugmasini bosing.",
            show_alert=True,
        )
        return

    await db.add_round_response(game["id"], callback.from_user.id)
    await callback.answer("❌ Yo'q — qabul qilindi")
    if callback.message:
        await callback.message.edit_text(
            f"🎯 Tanlangan raqam: <b>{current_num}</b>\n"
            + render_card_text(player["card"], player["marked"])
            + "\n❌ Sizda bu raqam yo'q. Keyingi raqamni kuting..."
        )

    updated_game = await db.get_game_by_id(game["id"])
    if updated_game:
        await _maybe_advance_round(bot, db, updated_game)


@router.callback_query(F.data.startswith("round_yes:"))
async def on_round_yes(
    callback: CallbackQuery,
    db: Database,
) -> None:
    code = callback.data.split(":")[1]
    game = await db.get_game_by_code(code)
    if not game or game["status"] != "active" or game["current_number"] is None:
        await callback.answer("Bu raund yakunlangan.", show_alert=True)
        return

    player = await db.get_game_player(game["id"], callback.from_user.id)
    if not player:
        await callback.answer("Siz bu o'yin ishtirokchisi emassiz.", show_alert=True)
        return

    current_num = game["current_number"]
    if callback.from_user.id in game["round_responses"]:
        await callback.answer("Siz bu raqamga allaqachon javob bergansiz.")
        return

    if not card_has_number(player["card"], current_num):
        await callback.answer(
            f"❌ Kartangizda {current_num} raqami yo'q! '❌ Yo'q' tugmasini bosing.",
            show_alert=True,
        )
        return

    await callback.answer(f"Kartangizdan {current_num} raqamini bosing!")
    if callback.message:
        await callback.message.edit_text(
            f"🎯 <b>Raqam tanlandi: {current_num}</b>\n"
            + render_card_text(player["card"], player["marked"], player["pending_mark"])
            + f"\n👇 Kartangizdan <b>{current_num}</b> raqami ustiga bosing:",
            reply_markup=lotto_card_keyboard(
                code, player["card"], player["marked"], player["pending_mark"]
            ),
        )


@router.callback_query(F.data.startswith("card_done:"))
async def on_card_already_marked(callback: CallbackQuery) -> None:
    num = callback.data.split(":")[2]
    await callback.answer(f"✅ {num} allaqachon belgilangan")


@router.callback_query(F.data.startswith("card_num:"))
async def on_card_number_clicked(
    callback: CallbackQuery,
    db: Database,
) -> None:
    _, code, num_str = callback.data.split(":")
    num = int(num_str)

    game = await db.get_game_by_code(code)
    if not game or game["status"] != "active":
        await callback.answer("Bu o'yin faol emas!", show_alert=True)
        return

    current_num = game["current_number"]
    if current_num is None or num != current_num:
        await callback.answer(
            f"❌ Hozir tanlangan raqam: {current_num or 'yoq'}! Faqat {current_num} ni bosing.",
            show_alert=True,
        )
        return

    player = await db.get_game_player(game["id"], callback.from_user.id)
    if not player:
        await callback.answer("Siz bu o'yin ishtirokchisi emassiz.", show_alert=True)
        return

    if not card_has_number(player["card"], num):
        await callback.answer("❌ Bu raqam kartangizda yo'q!", show_alert=True)
        return

    await db.set_player_pending_mark(game["id"], callback.from_user.id, num)
    await callback.answer(f"🟢 {num} yashil rangda belgilandi! Endi 'Raqamni belgiladim' tugmasini bosing.")

    if callback.message:
        try:
            await callback.message.edit_text(
                f"🎯 <b>Raqam tanlandi: {current_num}</b>\n"
                + render_card_text(player["card"], player["marked"], pending_mark=num)
                + f"\n🟢 <b>{num}</b> topildi! Tasdiqlash uchun pastdagi tugmani bosing:",
                reply_markup=lotto_card_keyboard(
                    code, player["card"], player["marked"], pending_mark=num
                ),
            )
        except TelegramBadRequest:
            pass


@router.callback_query(F.data.startswith("card_confirm:"))
async def on_card_confirm(
    callback: CallbackQuery,
    bot: Bot,
    db: Database,
) -> None:
    _, code, num_str = callback.data.split(":")
    num = int(num_str)

    game = await db.get_game_by_code(code)
    if not game or game["status"] != "active":
        await callback.answer("Bu o'yin faol emas!", show_alert=True)
        return

    if game["current_number"] != num:
        await callback.answer("Bu raund muddati tugagan.", show_alert=True)
        return

    player = await db.get_game_player(game["id"], callback.from_user.id)
    if not player or player["pending_mark"] != num:
        await callback.answer("Avval raqam ustiga bosing!", show_alert=True)
        return

    marked = await db.mark_player_number(game["id"], callback.from_user.id, num)
    await db.add_round_response(game["id"], callback.from_user.id)

    if callback.message:
        try:
            await callback.message.edit_text(
                f"🎯 Tanlangan raqam: <b>{num}</b>\n"
                + render_card_text(player["card"], marked)
                + f"\n✅ <b>{num}</b> raqami tasdiqlandi! Keyingi raqamni kuting...",
            )
        except TelegramBadRequest:
            pass

    win_row = check_winning_row(player["card"], marked)
    if not win_row:
        await callback.answer(f"✅ {num} tasdiqlandi!")
        updated_game = await db.get_game_by_id(game["id"])
        if updated_game:
            await _maybe_advance_round(bot, db, updated_game)
        return

    # G'olib aniqlandi!
    await db.finish_game(game["id"], callback.from_user.id)
    await callback.answer("🏆 TABRIKLAYMIZ! SIZ G'OLIB BO'LDINGIZ!", show_alert=True)

    players = await db.get_game_players(game["id"])
    total_pot = sum(p["bet_amount"] for p in players)
    winner_name = html.escape(player.get("full_name") or "O'yinchi")

    win_text = (
        "🏆 <b>O'YIN YAKUNLANDI — G'OLIB ANIQLANDI!</b>\n\n"
        f"🥇 <b>G'olib:</b> {winner_name}\n"
        f"🎯 <b>Yutgan qator:</b> {', '.join(map(str, win_row))}\n"
        f"💰 <b>Umumiy bank:</b> {format_money(total_pot)}\n"
        f"🎱 <b>Jami aytilgan raqamlar:</b> {len(game['called_numbers'])} ta"
    )

    recipients = {game["host_id"], *(p["user_id"] for p in players)}
    for uid in recipients:
        try:
            await bot.send_message(chat_id=uid, text=win_text)
        except (TelegramBadRequest, TelegramForbiddenError):
            pass

    # G'olibga kimlar yutuq pulini berishi kerakligini yuboramiz
    losers = [p for p in players if p["user_id"] != callback.from_user.id]
    if losers:
        payout_lines = [
            "💰 <b>Yutuq hisob-kitobi:</b>\n",
            "Sizga quyidagi o'yinchilar yutuq pulini berishi kerak:\n",
        ]
        total_due = 0
        for p in losers:
            pname = html.escape(p.get("full_name") or "O'yinchi")
            uname = f" (@{html.escape(p['username'])})" if p.get("username") else ""
            payout_lines.append(
                f"• {pname}{uname} — <b>{format_money(p['bet_amount'])}</b>"
            )
            total_due += int(p["bet_amount"])
        payout_lines.append(
            f"\n💵 <b>Jami sizga beriladigan summa:</b> {format_money(total_due)}"
        )
        try:
            await bot.send_message(
                chat_id=callback.from_user.id,
                text="\n".join(payout_lines),
            )
        except (TelegramBadRequest, TelegramForbiddenError):
            pass

        for p in losers:
            try:
                await bot.send_message(
                    chat_id=p["user_id"],
                    text=(
                        f"💸 Siz ushbu o'yinda <b>{format_money(p['bet_amount'])}</b> yutqazdingiz.\n"
                        f"Yutuq pulini g'olib <b>{winner_name}</b> ga berishingiz kerak."
                    ),
                )
            except (TelegramBadRequest, TelegramForbiddenError):
                pass


async def handle_host_number_input(
    message: Message,
    bot: Bot,
    db: Database,
) -> bool:
    """Agar foydalanuvchi faol o'yin boshlovchisi bo'lsa, kiritilgan 1-100 raqamni qayta ishlaydi."""
    if message.from_user is None or not message.text:
        return False

    game = await db.get_host_open_game(message.from_user.id)
    if not game or game["status"] != "active":
        return False

    players = await db.get_game_players(game["id"])
    if game["current_number"] is not None:
        done = len(game["round_responses"])
        await message.answer(
            f"⏳ Hali barcha o'yinchilar ({done}/{len(players)}) "
            f"<b>{game['current_number']}</b> raqamiga javob bermadi!\n"
            "Hamma javob bergach yangi raqam tanlashingiz mumkin.",
            reply_markup=host_active_keyboard(game["code"], waiting_round=True),
        )
        return True

    raw = message.text.strip()
    if not raw.isdigit():
        await message.answer("⚠️ Iltimos, 1 dan 100 gacha bo'lgan butun son kiriting!")
        return True

    num = int(raw)
    if num < 1 or num > 100:
        await message.answer("⚠️ Raqam 1 dan 100 gacha bo'lishi kerak!")
        return True

    if num in game["called_numbers"]:
        await message.answer(
            f"⚠️ <b>{num}</b> raqami allaqachon aytilgan! Boshqa raqam kiriting."
        )
        return True

    called = await db.add_called_number(game["id"], num)

    for p in players:
        try:
            await bot.send_message(
                chat_id=p["user_id"],
                text=(
                    f"🎯 <b>Raqam tanlandi: {num}</b>\n"
                    + render_card_text(p["card"], p["marked"])
                    + f"\nKartangizda <b>{num}</b> raqami bormi?"
                ),
                reply_markup=round_choice_keyboard(game["code"]),
            )
        except (TelegramBadRequest, TelegramForbiddenError):
            pass

    called_str = ", ".join(map(str, called))
    await message.answer(
        f"✅ <b>Raqam tanlandi: {num}</b>\n"
        f"⏳ O'yinchilar javobi kutilmoqda (0/{len(players)})...\n\n"
        f"📋 <b>Aytilgan raqamlar ({len(called)} ta):</b>\n{called_str}",
        reply_markup=host_active_keyboard(game["code"], waiting_round=True),
    )
    return True
