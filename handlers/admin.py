import html
import math
from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from config import Config
from database import Database
from game_logic import format_money
from keyboards import (
    BTN_ADMIN,
    admin_custom_func_detail_keyboard,
    admin_functions_keyboard,
    admin_games_keyboard,
    admin_main_keyboard,
    admin_setting_detail_keyboard,
    admin_setting_list_keyboard,
    admin_texts_menu_keyboard,
    admin_users_keyboard,
    build_main_menu_keyboard,
)

router = Router(name="admin")
PAGE_SIZE = 8


class AdminState(StatesGroup):
    editing_setting = State()
    adding_func_title = State()
    adding_func_text = State()
    editing_func_title = State()
    editing_func_text = State()
    broadcast_message = State()


def _is_admin(user_id: int, config: Config) -> bool:
    return user_id in config.admin_ids


async def _admin_home_text(db: Database) -> str:
    stats = await db.get_stats()
    games_count = await db.get_games_count()
    funcs_count = len(await db.get_custom_functions())
    return (
        "⚙️ <b>Admin Panel</b>\n\n"
        f"👥 Jami foydalanuvchilar: <b>{stats['total_started']}</b> (Ro'yxatdan o'tgan: <b>{stats['total_registered']}</b>)\n"
        f"🎮 Jami o'yinlar: <b>{games_count}</b>\n"
        f"🧩 Qo'shimcha funksiyalar: <b>{funcs_count}</b>\n\n"
        "Kerakli bo'limni tanlang:"
    )


@router.message(Command("admin"))
@router.message(F.text == BTN_ADMIN)
async def cmd_admin(
    message: Message,
    state: FSMContext,
    db: Database,
    config: Config,
) -> None:
    if message.from_user is None or not _is_admin(message.from_user.id, config):
        return

    await state.clear()
    await message.answer(
        await _admin_home_text(db),
        reply_markup=admin_main_keyboard(),
    )


@router.callback_query(F.data == "adm_home")
async def on_adm_home(
    callback: CallbackQuery,
    state: FSMContext,
    db: Database,
    config: Config,
) -> None:
    if not _is_admin(callback.from_user.id, config):
        await callback.answer("Ruxsat yo'q.", show_alert=True)
        return
    await state.clear()
    await callback.answer()
    if callback.message:
        await callback.message.edit_text(
            await _admin_home_text(db),
            reply_markup=admin_main_keyboard(),
        )


@router.callback_query(F.data == "adm_close")
async def on_adm_close(callback: CallbackQuery, state: FSMContext, config: Config) -> None:
    if not _is_admin(callback.from_user.id, config):
        return
    await state.clear()
    await callback.answer("Yopildi")
    if callback.message:
        await callback.message.delete()


# --- Users ---


@router.callback_query(F.data.startswith("adm_users:"))
async def on_adm_users(
    callback: CallbackQuery,
    db: Database,
    config: Config,
) -> None:
    if not _is_admin(callback.from_user.id, config):
        await callback.answer("Ruxsat yo'q.", show_alert=True)
        return

    page = int(callback.data.split(":")[1])
    total = await db.get_users_count()
    total_pages = max(1, math.ceil(total / PAGE_SIZE))
    page = max(0, min(page, total_pages - 1))

    users = await db.get_users_page(offset=page * PAGE_SIZE, limit=PAGE_SIZE)
    await callback.answer()
    if callback.message:
        await callback.message.edit_text(
            f"👥 <b>Foydalanuvchilar ro'yxati</b> (Jami: {total} ta | Sahifa {page + 1}/{total_pages}):\n\n"
            "Batafsil ma'lumot uchun foydalanuvchini tanlang:",
            reply_markup=admin_users_keyboard(users, page, total_pages),
        )


@router.callback_query(F.data.startswith("adm_user:"))
async def on_adm_user_detail(
    callback: CallbackQuery,
    db: Database,
    config: Config,
) -> None:
    if not _is_admin(callback.from_user.id, config):
        await callback.answer("Ruxsat yo'q.", show_alert=True)
        return

    _, uid_str, page_str = callback.data.split(":")
    uid = int(uid_str)
    user = await db.get_user(uid)
    if not user:
        await callback.answer("Foydalanuvchi topilmadi.", show_alert=True)
        return

    ref_count = await db.get_referral_count(uid)
    gstats = await db.get_user_game_stats(uid)
    username = f"@{user['username']}" if user.get("username") else "Mavjud emas"
    status = "✅ Ro'yxatdan o'tgan" if user["is_registered"] == 1 else "⏳ Tugallanmagan"

    text = (
        "👤 <b>Foydalanuvchi ma'lumotlari</b>\n\n"
        f"• <b>Ism-familiya:</b> {html.escape(user.get('full_name') or '-')}\n"
        f"• <b>Telefon:</b> <code>{html.escape(user.get('phone') or '-')}</code>\n"
        f"• <b>Username:</b> {html.escape(username)}\n"
        f"• <b>ID:</b> <code>{uid}</code>\n"
        f"• <b>Holat:</b> {status}\n"
        f"• <b>Referallar:</b> {ref_count} ta\n"
        f"• <b>Sana:</b> {user['created_at'][:10]}\n\n"
        "🎮 <b>O'yin statistikasi:</b>\n"
        f"• <b>Ishtirok etgan o'yinlar:</b> {gstats['games_played']} ta\n"
        f"• <b>Yutgan:</b> {gstats['wins']} ta (+{format_money(gstats['total_won'])})\n"
        f"• <b>Yutqazgan:</b> {gstats['losses']} ta (-{format_money(gstats['total_lost'])})"
    )

    await callback.answer()
    if callback.message:
        await callback.message.edit_text(
            text,
            reply_markup=InlineKeyboardMarkup(
                inline_keyboard=[
                    [InlineKeyboardButton(text="🔙 Ro'yxatga qaytish", callback_data=f"adm_users:{page_str}")]
                ]
            ),
        )


# --- Game History ---


@router.callback_query(F.data.startswith("adm_games:"))
async def on_adm_games(
    callback: CallbackQuery,
    db: Database,
    config: Config,
) -> None:
    if not _is_admin(callback.from_user.id, config):
        await callback.answer("Ruxsat yo'q.", show_alert=True)
        return

    page = int(callback.data.split(":")[1])
    total = await db.get_games_count()
    total_pages = max(1, math.ceil(total / PAGE_SIZE))
    page = max(0, min(page, total_pages - 1))

    games = await db.get_games_page(offset=page * PAGE_SIZE, limit=PAGE_SIZE)
    await callback.answer()
    if callback.message:
        await callback.message.edit_text(
            f"🎮 <b>O'yinlar tarixi</b> (Jami: {total} ta | Sahifa {page + 1}/{total_pages}):\n\n"
            "Batafsil ma'lumot uchun o'yinni tanlang:",
            reply_markup=admin_games_keyboard(games, page, total_pages),
        )


@router.callback_query(F.data.startswith("adm_game:"))
async def on_adm_game_detail(
    callback: CallbackQuery,
    db: Database,
    config: Config,
) -> None:
    if not _is_admin(callback.from_user.id, config):
        await callback.answer("Ruxsat yo'q.", show_alert=True)
        return

    _, gid_str, page_str = callback.data.split(":")
    details = await db.get_game_full_details(int(gid_str))
    if not details:
        await callback.answer("O'yin topilmadi.", show_alert=True)
        return

    g = details["game"]
    host = details["host"] or {}
    winner = details["winner"]
    players = details["players"]

    host_name = html.escape(host.get("full_name") or str(g["host_id"]))
    total_pot = sum(p["bet_amount"] for p in players)

    status_map = {
        "waiting": "⏳ Kutilmoqda",
        "active": "🎮 Jarayonda",
        "finished": "🏆 Yakunlangan",
        "cancelled": "🛑 Bekor qilingan",
    }

    lines = [
        f"🎲 <b>O'yin #{g['code']}</b>\n",
        f"• <b>Holat:</b> {status_map.get(g['status'], g['status'])}",
        f"• <b>Yaratgan (Boshlovchi):</b> {host_name} (<code>{g['host_id']}</code>)",
        f"• <b>Minimal tikish:</b> {format_money(g['min_bet'])}",
        f"• <b>Umumiy bank:</b> {format_money(total_pot)}",
        f"• <b>Yaratilgan:</b> {g['created_at'][:16].replace('T', ' ')}",
    ]

    if winner:
        lines.append(
            f"• <b>🥇 G'olib:</b> {html.escape(winner.get('full_name') or str(winner['user_id']))} "
            f"(<code>{winner['user_id']}</code>)"
        )

    lines.append(f"\n👥 <b>O'yinchilar ({len(players)} ta):</b>")
    if players:
        for i, p in enumerate(players, 1):
            pname = html.escape(p.get("full_name") or str(p["user_id"]))
            win_mark = " 🏆" if g.get("winner_id") == p["user_id"] else ""
            lines.append(
                f"{i}. {pname} (<code>{p['user_id']}</code>) — {format_money(p['bet_amount'])}{win_mark}"
            )
    else:
        lines.append("— Hech kim qo'shilmagan")

    called = g["called_numbers"]
    if called:
        lines.append(f"\n🎱 <b>Aytilgan raqamlar ({len(called)} ta):</b> {', '.join(map(str, called))}")

    await callback.answer()
    if callback.message:
        await callback.message.edit_text(
            "\n".join(lines),
            reply_markup=InlineKeyboardMarkup(
                inline_keyboard=[
                    [InlineKeyboardButton(text="🔙 O'yinlar tarixiga", callback_data=f"adm_games:{page_str}")]
                ]
            ),
        )


# --- Texts & Button Names ---


@router.callback_query(F.data == "adm_texts")
async def on_adm_texts(callback: CallbackQuery, config: Config) -> None:
    if not _is_admin(callback.from_user.id, config):
        return
    await callback.answer()
    if callback.message:
        await callback.message.edit_text(
            "📝 <b>Matnlar va tugma nomlarini tahrirlash</b>\n\nBo'limni tanlang:",
            reply_markup=admin_texts_menu_keyboard(),
        )


@router.callback_query(F.data.startswith("adm_cat:"))
async def on_adm_cat(callback: CallbackQuery, db: Database, config: Config) -> None:
    if not _is_admin(callback.from_user.id, config):
        return
    cat = callback.data.split(":")[1]
    rows = await db.get_settings_by_category(cat)
    title = "🔘 <b>Tugma nomlari</b>" if cat == "button" else "💬 <b>Xabar matnlari</b>"
    await callback.answer()
    if callback.message:
        await callback.message.edit_text(
            f"{title}\n\nTahrirlash uchun elementni tanlang:",
            reply_markup=admin_setting_list_keyboard(rows, cat),
        )


@router.callback_query(F.data.startswith("adm_set:"))
async def on_adm_set_detail(callback: CallbackQuery, db: Database, config: Config) -> None:
    if not _is_admin(callback.from_user.id, config):
        return
    key = callback.data.split(":")[1]
    row = await db.get_setting_row(key)
    if not row:
        await callback.answer("Topilmadi", show_alert=True)
        return
    await callback.answer()
    if callback.message:
        await callback.message.edit_text(
            f"⚙️ <b>{html.escape(row['label'])}</b>\n\n"
            f"<b>Hozirgi qiymati:</b>\n<code>{html.escape(row['value'])}</code>",
            reply_markup=admin_setting_detail_keyboard(key, row["category"]),
        )


@router.callback_query(F.data.startswith("adm_resetset:"))
async def on_adm_reset_set(callback: CallbackQuery, db: Database, config: Config) -> None:
    if not _is_admin(callback.from_user.id, config):
        return
    key = callback.data.split(":")[1]
    await db.reset_setting(key)
    row = await db.get_setting_row(key)
    await callback.answer("♻️ Asl holatiga qaytarildi!")
    if callback.message and row:
        await callback.message.edit_text(
            f"⚙️ <b>{html.escape(row['label'])}</b>\n\n"
            f"<b>Hozirgi qiymati:</b>\n<code>{html.escape(row['value'])}</code>",
            reply_markup=admin_setting_detail_keyboard(key, row["category"]),
        )


@router.callback_query(F.data.startswith("adm_editset:"))
async def on_adm_edit_set(
    callback: CallbackQuery,
    state: FSMContext,
    db: Database,
    config: Config,
) -> None:
    if not _is_admin(callback.from_user.id, config):
        return
    key = callback.data.split(":")[1]
    row = await db.get_setting_row(key)
    if not row:
        return
    await state.set_state(AdminState.editing_setting)
    await state.update_data(edit_key=key)
    await callback.answer()
    if callback.message:
        await callback.message.edit_text(
            f"✏️ <b>{html.escape(row['label'])}</b> uchun yangi matnni yuboring:\n\n"
            f"Hozirgi: <code>{html.escape(row['value'])}</code>"
        )


@router.message(AdminState.editing_setting, F.text)
async def on_adm_setting_value_entered(
    message: Message,
    state: FSMContext,
    db: Database,
    config: Config,
) -> None:
    if message.from_user is None or not _is_admin(message.from_user.id, config):
        return
    data = await state.get_data()
    key = data.get("edit_key")
    if not key:
        await state.clear()
        return

    new_val = message.text.strip()
    await db.update_setting(key, new_val)
    await state.clear()

    await message.answer(
        "✅ Muvaffaqiyatli saqlandi!",
        reply_markup=await build_main_menu_keyboard(db, is_admin=True),
    )
    await message.answer(
        await _admin_home_text(db),
        reply_markup=admin_main_keyboard(),
    )


# --- Functions Management ---


@router.callback_query(F.data == "adm_funcs")
async def on_adm_funcs(callback: CallbackQuery, db: Database, config: Config) -> None:
    if not _is_admin(callback.from_user.id, config):
        return
    custom_funcs = await db.get_custom_functions()
    features = await db.get_settings_by_category("feature")
    await callback.answer()
    if callback.message:
        await callback.message.edit_text(
            "🧩 <b>Bot funksiyalarini boshqarish</b>\n\n"
            "Mavjud bo'limlarni yoqib/o'chirishingiz yoki yangi tugma/funksiya qo'shishingiz mumkin:",
            reply_markup=admin_functions_keyboard(custom_funcs, features),
        )


@router.callback_query(F.data.startswith("adm_feat_toggle:"))
async def on_adm_feat_toggle(callback: CallbackQuery, db: Database, config: Config) -> None:
    if not _is_admin(callback.from_user.id, config):
        return
    key = callback.data.split(":")[1]
    cur = await db.get_setting(key)
    new_val = "0" if cur == "1" else "1"
    await db.update_setting(key, new_val)
    custom_funcs = await db.get_custom_functions()
    features = await db.get_settings_by_category("feature")
    await callback.answer("Yangilandi!")
    if callback.message:
        await callback.message.edit_reply_markup(
            reply_markup=admin_functions_keyboard(custom_funcs, features)
        )


@router.callback_query(F.data == "adm_cf_add")
async def on_adm_cf_add(callback: CallbackQuery, state: FSMContext, config: Config) -> None:
    if not _is_admin(callback.from_user.id, config):
        return
    await state.set_state(AdminState.adding_func_title)
    await callback.answer()
    if callback.message:
        await callback.message.edit_text(
            "➕ <b>Yangi funksiya (bo'lim) qo'shish</b>\n\n"
            "1-qadam: Asosiy menyuda ko'rinadigan tugma nomini kiriting (masalan: <code>🎁 Bonuslar</code>):"
        )


@router.message(AdminState.adding_func_title, F.text)
async def on_adm_cf_title_entered(message: Message, state: FSMContext, config: Config) -> None:
    if message.from_user is None or not _is_admin(message.from_user.id, config):
        return
    title = message.text.strip()
    if len(title) < 2 or len(title) > 40:
        await message.answer("⚠️ Tugma nomi 2 dan 40 tagacha belgi bo'lishi kerak:")
        return
    await state.update_data(cf_title=title)
    await state.set_state(AdminState.adding_func_text)
    await message.answer(
        "2-qadam: Foydalanuvchi ushbu tugmani bosganda bot yuboradigan javob matnini kiriting:"
    )


@router.message(AdminState.adding_func_text, F.text)
async def on_adm_cf_text_entered(
    message: Message, state: FSMContext, db: Database, config: Config
) -> None:
    if message.from_user is None or not _is_admin(message.from_user.id, config):
        return
    data = await state.get_data()
    title = data.get("cf_title")
    if not title:
        await state.clear()
        return
    await db.create_custom_function(title=title, response_text=message.text.strip())
    await state.clear()
    await message.answer(
        f"✅ <b>{html.escape(title)}</b> funksiyasi qo'shildi va menyuga joylandi!",
        reply_markup=await build_main_menu_keyboard(db, is_admin=True),
    )
    await message.answer(
        await _admin_home_text(db),
        reply_markup=admin_main_keyboard(),
    )


@router.callback_query(F.data.startswith("adm_cf:"))
async def on_adm_cf_detail(callback: CallbackQuery, db: Database, config: Config) -> None:
    if not _is_admin(callback.from_user.id, config):
        return
    func_id = int(callback.data.split(":")[1])
    cf = await db.get_custom_function(func_id)
    if not cf:
        await callback.answer("Topilmadi", show_alert=True)
        return
    status = "🟢 Yoqilgan" if cf["is_active"] == 1 else "🔴 O'chirilgan"
    await callback.answer()
    if callback.message:
        await callback.message.edit_text(
            f"🧩 <b>Funksiya: {html.escape(cf['title'])}</b>\n"
            f"Holat: {status}\n\n"
            f"<b>Javob matni:</b>\n{html.escape(cf['response_text'])}",
            reply_markup=admin_custom_func_detail_keyboard(func_id, cf["is_active"]),
        )


@router.callback_query(F.data.startswith("adm_cf_toggle:"))
async def on_adm_cf_toggle(callback: CallbackQuery, db: Database, config: Config) -> None:
    if not _is_admin(callback.from_user.id, config):
        return
    func_id = int(callback.data.split(":")[1])
    cf = await db.get_custom_function(func_id)
    if not cf:
        return
    new_active = 0 if cf["is_active"] == 1 else 1
    await db.update_custom_function(func_id, is_active=new_active)
    cf = await db.get_custom_function(func_id)
    await callback.answer("Yangilandi")
    if callback.message and cf:
        status = "🟢 Yoqilgan" if cf["is_active"] == 1 else "🔴 O'chirilgan"
        await callback.message.edit_text(
            f"🧩 <b>Funksiya: {html.escape(cf['title'])}</b>\n"
            f"Holat: {status}\n\n"
            f"<b>Javob matni:</b>\n{html.escape(cf['response_text'])}",
            reply_markup=admin_custom_func_detail_keyboard(func_id, cf["is_active"]),
        )


@router.callback_query(F.data.startswith("adm_cf_del:"))
async def on_adm_cf_delete(callback: CallbackQuery, db: Database, config: Config) -> None:
    if not _is_admin(callback.from_user.id, config):
        return
    func_id = int(callback.data.split(":")[1])
    await db.delete_custom_function(func_id)
    custom_funcs = await db.get_custom_functions()
    features = await db.get_settings_by_category("feature")
    await callback.answer("🗑 O'chirildi!")
    if callback.message:
        await callback.message.edit_text(
            "🧩 <b>Bot funksiyalarini boshqarish</b>\n\nFunksiya o'chirildi.",
            reply_markup=admin_functions_keyboard(custom_funcs, features),
        )


@router.callback_query(F.data.startswith("adm_cf_title:"))
async def on_adm_cf_edit_title(
    callback: CallbackQuery, state: FSMContext, config: Config
) -> None:
    if not _is_admin(callback.from_user.id, config):
        return
    func_id = int(callback.data.split(":")[1])
    await state.set_state(AdminState.editing_func_title)
    await state.update_data(cf_id=func_id)
    await callback.answer()
    if callback.message:
        await callback.message.edit_text("✏️ Funksiya uchun yangi tugma nomini yuboring:")


@router.message(AdminState.editing_func_title, F.text)
async def on_adm_cf_new_title(
    message: Message, state: FSMContext, db: Database, config: Config
) -> None:
    if message.from_user is None or not _is_admin(message.from_user.id, config):
        return
    data = await state.get_data()
    func_id = data.get("cf_id")
    if func_id:
        await db.update_custom_function(int(func_id), title=message.text.strip())
    await state.clear()
    await message.answer(
        "✅ Tugma nomi yangilandi!",
        reply_markup=await build_main_menu_keyboard(db, is_admin=True),
    )


@router.callback_query(F.data.startswith("adm_cf_text:"))
async def on_adm_cf_edit_text(
    callback: CallbackQuery, state: FSMContext, config: Config
) -> None:
    if not _is_admin(callback.from_user.id, config):
        return
    func_id = int(callback.data.split(":")[1])
    await state.set_state(AdminState.editing_func_text)
    await state.update_data(cf_id=func_id)
    await callback.answer()
    if callback.message:
        await callback.message.edit_text("📝 Funksiya uchun yangi javob matnini yuboring:")


@router.message(AdminState.editing_func_text, F.text)
async def on_adm_cf_new_text(
    message: Message, state: FSMContext, db: Database, config: Config
) -> None:
    if message.from_user is None or not _is_admin(message.from_user.id, config):
        return
    data = await state.get_data()
    func_id = data.get("cf_id")
    if func_id:
        await db.update_custom_function(int(func_id), response_text=message.text.strip())
    await state.clear()
    await message.answer(
        "✅ Funksiya matni yangilandi!",
        reply_markup=await build_main_menu_keyboard(db, is_admin=True),
    )


# --- Broadcast ---


@router.callback_query(F.data == "adm_broadcast")
async def on_adm_broadcast(
    callback: CallbackQuery, state: FSMContext, config: Config
) -> None:
    if not _is_admin(callback.from_user.id, config):
        return
    await state.set_state(AdminState.broadcast_message)
    await callback.answer()
    if callback.message:
        await callback.message.edit_text(
            "📢 <b>Barcha foydalanuvchilarga xabar yuborish</b>\n\n"
            "Yubormoqchi bo'lgan xabar matnini yozing (bekor qilish uchun /admin bosing):"
        )


@router.message(AdminState.broadcast_message)
async def on_adm_broadcast_send(
    message: Message,
    state: FSMContext,
    bot: Bot,
    db: Database,
    config: Config,
) -> None:
    if message.from_user is None or not _is_admin(message.from_user.id, config):
        return
    await state.clear()
    user_ids = await db.get_all_user_ids()
    sent_ok = 0
    failed = 0
    for uid in user_ids:
        try:
            await message.copy_to(chat_id=uid)
            sent_ok += 1
        except (TelegramBadRequest, TelegramForbiddenError):
            failed += 1
    await message.answer(
        f"📢 Xabar yuborish yakunlandi!\n✅ Yuborildi: {sent_ok} ta\n❌ Yuborilmadi: {failed} ta",
        reply_markup=admin_main_keyboard(),
    )
