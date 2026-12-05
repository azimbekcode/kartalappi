from typing import TYPE_CHECKING, Any, Optional
from urllib.parse import quote
from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
)

if TYPE_CHECKING:
    from database import Database


BTN_PROFILE = "👤 Men haqimda"
BTN_REFERRALS = "👥 Referallar"
BTN_ABOUT = "ℹ️ Bot haqida"
BTN_START_GAME = "🎮 O'yinni boshlash"
BTN_STATS = "📊 Statistika"
BTN_SHARE_PHONE = "📱 Telefon raqamni yuborish"
BTN_ADMIN = "⚙️ Admin panel"


def subscription_keyboard(channel_url: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="📢 Kanalga a'zo bo'lish",
                    url=channel_url,
                )
            ],
            [
                InlineKeyboardButton(
                    text="✅ Tekshirish",
                    callback_data="check_subscription",
                )
            ],
        ]
    )


def phone_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [
                KeyboardButton(
                    text=BTN_SHARE_PHONE,
                    request_contact=True,
                )
            ]
        ],
        resize_keyboard=True,
        one_time_keyboard=True,
    )


def main_menu_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [
                KeyboardButton(text=BTN_PROFILE),
                KeyboardButton(text=BTN_REFERRALS),
            ],
            [
                KeyboardButton(text=BTN_START_GAME),
            ],
            [
                KeyboardButton(text=BTN_ABOUT),
                KeyboardButton(text=BTN_STATS),
            ],
        ],
        resize_keyboard=True,
    )


def referral_share_keyboard(ref_link: str) -> InlineKeyboardMarkup:
    share_text = quote("Salom! Ushbu botga qo'shiling va o'yinda ishtirok eting:")
    share_url = f"https://t.me/share/url?url={quote(ref_link)}&text={share_text}"
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="📤 Do'stlarga ulashish",
                    url=share_url,
                )
            ]
        ]
    )


MIN_BET_OPTIONS = [10_000, 20_000, 30_000, 40_000, 50_000]


def min_bet_keyboard() -> InlineKeyboardMarkup:
    buttons = [
        InlineKeyboardButton(
            text=f"{amt // 1000} 000 so'm",
            callback_data=f"game_minbet:{amt}",
        )
        for amt in MIN_BET_OPTIONS
    ]
    rows = [buttons[i : i + 2] for i in range(0, len(buttons), 2)]
    rows.append([InlineKeyboardButton(text="❌ Bekor qilish", callback_data="game_create_cancel")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def host_lobby_keyboard(
    game_code: str,
    join_link: str,
    players_count: int,
) -> InlineKeyboardMarkup:
    share_text = quote("🎲 Lappi o'yiniga qo'shiling! Havola orqali kiring:")
    share_url = f"https://t.me/share/url?url={quote(join_link)}&text={share_text}"
    rows: list[list[InlineKeyboardButton]] = [
        [InlineKeyboardButton(text="📤 O'yinchilarni taklif qilish", url=share_url)]
    ]
    if players_count >= 1:
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"▶️ O'yinni boshlash ({players_count} o'yinchi)",
                    callback_data=f"game_start:{game_code}",
                )
            ]
        )
    rows.append(
        [
            InlineKeyboardButton(
                text="🔄 Yangilash",
                callback_data=f"game_refresh:{game_code}",
            ),
            InlineKeyboardButton(
                text="❌ Bekor qilish",
                callback_data=f"game_cancel:{game_code}",
            ),
        ]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def host_active_keyboard(
    game_code: str, waiting_round: bool = False
) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    if waiting_round:
        rows.append(
            [
                InlineKeyboardButton(
                    text="⏩ Keyingi raqamga o'tish",
                    callback_data=f"game_skip_round:{game_code}",
                )
            ]
        )
    rows.append(
        [
            InlineKeyboardButton(
                text="🛑 O'yinni to'xtatish",
                callback_data=f"game_cancel:{game_code}",
            )
        ]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def round_choice_keyboard(game_code: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="✅ Bor",
                    callback_data=f"round_yes:{game_code}",
                ),
                InlineKeyboardButton(
                    text="❌ Yo'q",
                    callback_data=f"round_no:{game_code}",
                ),
            ]
        ]
    )


def player_bet_keyboard(game_code: str, min_bet: int) -> InlineKeyboardMarkup:
    amounts = sorted({min_bet, min_bet + 10_000, min_bet + 20_000, 50_000, 100_000})
    amounts = [a for a in amounts if a >= min_bet][:4]
    buttons = [
        InlineKeyboardButton(
            text=f"{a // 1000} 000 so'm",
            callback_data=f"game_bet:{game_code}:{a}",
        )
        for a in amounts
    ]
    rows = [buttons[i : i + 2] for i in range(0, len(buttons), 2)]
    rows.append([InlineKeyboardButton(text="❌ Bekor qilish", callback_data="game_join_cancel")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def lotto_card_keyboard(
    game_code: str,
    card: list[list[Optional[int]]],
    marked: list[int],
    pending_mark: Optional[int] = None,
) -> InlineKeyboardMarkup:
    marked_set = set(marked)
    keyboard: list[list[InlineKeyboardButton]] = []
    for row in card:
        btn_row: list[InlineKeyboardButton] = []
        for cell in row:
            if cell is None:
                continue
            if cell in marked_set:
                btn_row.append(
                    InlineKeyboardButton(
                        text=f"✅ {cell}",
                        callback_data=f"card_done:{game_code}:{cell}",
                    )
                )
            elif cell == pending_mark:
                btn_row.append(
                    InlineKeyboardButton(
                        text=f"🟢 {cell}",
                        callback_data=f"card_num:{game_code}:{cell}",
                    )
                )
            else:
                btn_row.append(
                    InlineKeyboardButton(
                        text=str(cell),
                        callback_data=f"card_num:{game_code}:{cell}",
                    )
                )
        keyboard.append(btn_row)

    if pending_mark is not None:
        keyboard.append(
            [
                InlineKeyboardButton(
                    text=f"✅ Raqamni belgiladim ({pending_mark})",
                    callback_data=f"card_confirm:{game_code}:{pending_mark}",
                )
            ]
        )

    return InlineKeyboardMarkup(inline_keyboard=keyboard)


async def build_main_menu_keyboard(
    db: "Database", is_admin: bool = False
) -> ReplyKeyboardMarkup:
    btn_profile = await db.get_setting("btn_profile")
    btn_referrals = await db.get_setting("btn_referrals")
    btn_about = await db.get_setting("btn_about")
    btn_start_game = await db.get_setting("btn_start_game")
    btn_stats = await db.get_setting("btn_stats")

    feat_referrals = await db.get_setting("feat_referrals") == "1"
    feat_game = await db.get_setting("feat_game") == "1"
    feat_stats = await db.get_setting("feat_stats") == "1"

    rows: list[list[KeyboardButton]] = []
    row1 = [KeyboardButton(text=btn_profile)]
    if feat_referrals:
        row1.append(KeyboardButton(text=btn_referrals))
    rows.append(row1)

    if feat_game:
        rows.append([KeyboardButton(text=btn_start_game)])

    row3 = [KeyboardButton(text=btn_about)]
    if feat_stats:
        row3.append(KeyboardButton(text=btn_stats))
    rows.append(row3)

    custom_funcs = await db.get_custom_functions(only_active=True)
    if custom_funcs:
        cf_buttons = [KeyboardButton(text=cf["title"]) for cf in custom_funcs]
        for i in range(0, len(cf_buttons), 2):
            rows.append(cf_buttons[i : i + 2])

    if is_admin:
        rows.append([KeyboardButton(text=BTN_ADMIN)])

    return ReplyKeyboardMarkup(keyboard=rows, resize_keyboard=True)


# --- Admin Panel Keyboards ---


def admin_main_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="👥 Foydalanuvchilar", callback_data="adm_users:0"),
                InlineKeyboardButton(text="🎮 O'yinlar tarixi", callback_data="adm_games:0"),
            ],
            [
                InlineKeyboardButton(text="📝 Matnlar va tugmalar", callback_data="adm_texts"),
                InlineKeyboardButton(text="🧩 Funksiyalar", callback_data="adm_funcs"),
            ],
            [
                InlineKeyboardButton(text="📢 Xabar yuborish", callback_data="adm_broadcast"),
            ],
            [
                InlineKeyboardButton(text="❌ Yopish", callback_data="adm_close"),
            ],
        ]
    )


def admin_users_keyboard(
    users: list[dict[str, Any]], page: int, total_pages: int
) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    for u in users:
        name = u.get("full_name") or u.get("username") or str(u["user_id"])
        status = "✅" if u.get("is_registered") == 1 else "⏳"
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"{status} {name} ({u['user_id']})",
                    callback_data=f"adm_user:{u['user_id']}:{page}",
                )
            ]
        )
    nav: list[InlineKeyboardButton] = []
    if page > 0:
        nav.append(InlineKeyboardButton(text="⬅️ Oldingi", callback_data=f"adm_users:{page - 1}"))
    if page + 1 < total_pages:
        nav.append(InlineKeyboardButton(text="Keyingi ➡️", callback_data=f"adm_users:{page + 1}"))
    if nav:
        rows.append(nav)
    rows.append([InlineKeyboardButton(text="🔙 Admin menyu", callback_data="adm_home")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def admin_games_keyboard(
    games: list[dict[str, Any]], page: int, total_pages: int
) -> InlineKeyboardMarkup:
    status_emoji = {
        "waiting": "⏳",
        "active": "🎮",
        "finished": "🏆",
        "cancelled": "🛑",
    }
    rows: list[list[InlineKeyboardButton]] = []
    for g in games:
        em = status_emoji.get(g["status"], "🎲")
        host = g.get("host_name") or str(g["host_id"])
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"{em} #{g['code']} | {host} ({g['players_count']} o'yinchi)",
                    callback_data=f"adm_game:{g['id']}:{page}",
                )
            ]
        )
    nav: list[InlineKeyboardButton] = []
    if page > 0:
        nav.append(InlineKeyboardButton(text="⬅️ Oldingi", callback_data=f"adm_games:{page - 1}"))
    if page + 1 < total_pages:
        nav.append(InlineKeyboardButton(text="Keyingi ➡️", callback_data=f"adm_games:{page + 1}"))
    if nav:
        rows.append(nav)
    rows.append([InlineKeyboardButton(text="🔙 Admin menyu", callback_data="adm_home")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def admin_texts_menu_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="🔘 Tugma nomlari", callback_data="adm_cat:button"),
                InlineKeyboardButton(text="💬 Xabar matnlari", callback_data="adm_cat:message"),
            ],
            [InlineKeyboardButton(text="🔙 Admin menyu", callback_data="adm_home")],
        ]
    )


def admin_setting_list_keyboard(
    rows_data: list[dict[str, Any]], category: str
) -> InlineKeyboardMarkup:
    rows = [
        [
            InlineKeyboardButton(
                text=r["label"],
                callback_data=f"adm_set:{r['key']}",
            )
        ]
        for r in rows_data
    ]
    rows.append([InlineKeyboardButton(text="🔙 Orqaga", callback_data="adm_texts")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def admin_setting_detail_keyboard(key: str, category: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="✏️ O'zgartirish", callback_data=f"adm_editset:{key}"),
                InlineKeyboardButton(text="♻️ Asliga qaytarish", callback_data=f"adm_resetset:{key}"),
            ],
            [InlineKeyboardButton(text="🔙 Orqaga", callback_data=f"adm_cat:{category}")],
        ]
    )


def admin_functions_keyboard(
    custom_funcs: list[dict[str, Any]], feature_rows: list[dict[str, Any]]
) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = [
        [
            InlineKeyboardButton(
                text="➕ Yangi funksiya qo'shish",
                callback_data="adm_cf_add",
            )
        ]
    ]
    for f in feature_rows:
        state_icon = "🟢 Yoqilgan" if f["value"] == "1" else "🔴 O'chirilgan"
        short_label = f["label"].split("(")[0].strip()
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"{short_label}: {state_icon}",
                    callback_data=f"adm_feat_toggle:{f['key']}",
                )
            ]
        )
    for cf in custom_funcs:
        icon = "🟢" if cf["is_active"] == 1 else "🔴"
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"{icon} {cf['title']}",
                    callback_data=f"adm_cf:{cf['id']}",
                )
            ]
        )
    rows.append([InlineKeyboardButton(text="🔙 Admin menyu", callback_data="adm_home")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def admin_custom_func_detail_keyboard(func_id: int, is_active: int) -> InlineKeyboardMarkup:
    toggle_text = "🔴 O'chirish" if is_active == 1 else "🟢 Yoqish"
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="✏️ Nomini o'zgartirish", callback_data=f"adm_cf_title:{func_id}"),
                InlineKeyboardButton(text="📝 Matnini o'zgartirish", callback_data=f"adm_cf_text:{func_id}"),
            ],
            [
                InlineKeyboardButton(text=toggle_text, callback_data=f"adm_cf_toggle:{func_id}"),
                InlineKeyboardButton(text="🗑 O'chirish", callback_data=f"adm_cf_del:{func_id}"),
            ],
            [InlineKeyboardButton(text="🔙 Orqaga", callback_data="adm_funcs")],
        ]
    )
