import json
import secrets
import string
from datetime import datetime, timezone
from typing import Any, Optional
import aiosqlite


DEFAULT_SETTINGS: dict[str, tuple[str, str, str]] = {
    # key: (value, label, category)
    "btn_profile": ("👤 Men haqimda", "Men haqimda tugmasi", "button"),
    "btn_referrals": ("👥 Referallar", "Referallar tugmasi", "button"),
    "btn_about": ("ℹ️ Bot haqida", "Bot haqida tugmasi", "button"),
    "btn_start_game": ("🎮 O'yinni boshlash", "O'yinni boshlash tugmasi", "button"),
    "btn_stats": ("📊 Statistika", "Statistika tugmasi", "button"),
    "msg_welcome": (
        "👋 Xush kelibsiz, <b>{name}</b>!\n\nQuyidagi menyudan kerakli bo'limni tanlang:",
        "Xush kelibsiz xabari ({name})",
        "message",
    ),
    "msg_about": (
        "ℹ️ <b>Bot haqida</b>\n\n"
        "🤖 <b>Bot:</b> @{bot_username}\n"
        "📢 <b>Rasmiy kanal:</b> @{channel_username}\n\n"
        "Ushbu bot orqali ro'yxatdan o'tishingiz, do'stlaringizni taklif qilishingiz "
        "va o'yinlarda ishtirok etishingiz mumkin.",
        "Bot haqida matni",
        "message",
    ),
    "msg_sub_required": (
        "🔒 Botdan foydalanish uchun avval majburiy kanalimizga a'zo bo'ling.\n\n"
        "Kanalga a'zo bo'lgach, <b>✅ Tekshirish</b> tugmasini bosing:",
        "Majburiy kanal xabari",
        "message",
    ),
    "feat_referrals": ("1", "Referallar bo'limi (1=yoqilgan, 0=o'chirilgan)", "feature"),
    "feat_game": ("1", "O'yin bo'limi (1=yoqilgan, 0=o'chirilgan)", "feature"),
    "feat_stats": ("1", "Statistika bo'limi (1=yoqilgan, 0=o'chirilgan)", "feature"),
}


class Database:
    """Async SQLite ma'lumotlar bazasi bilan ishlash klassi."""

    def __init__(self, db_path: str) -> None:
        self.db_path = db_path

    async def init(self) -> None:
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                """
                CREATE TABLE IF NOT EXISTS users (
                    user_id INTEGER PRIMARY KEY,
                    username TEXT,
                    full_name TEXT,
                    phone TEXT,
                    referred_by INTEGER,
                    is_registered INTEGER NOT NULL DEFAULT 0,
                    pending_game TEXT,
                    created_at TEXT NOT NULL,
                    registered_at TEXT
                )
                """
            )
            # Eski bazada pending_game ustuni bo'lmasa qo'shamiz
            async with db.execute("PRAGMA table_info(users)") as cursor:
                columns = {row[1] for row in await cursor.fetchall()}
            if "pending_game" not in columns:
                await db.execute("ALTER TABLE users ADD COLUMN pending_game TEXT")

            await db.execute(
                """
                CREATE TABLE IF NOT EXISTS games (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    code TEXT NOT NULL UNIQUE,
                    host_id INTEGER NOT NULL,
                    min_bet INTEGER NOT NULL,
                    status TEXT NOT NULL DEFAULT 'waiting',
                    called_numbers TEXT NOT NULL DEFAULT '[]',
                    current_number INTEGER,
                    round_responses TEXT NOT NULL DEFAULT '[]',
                    winner_id INTEGER,
                    created_at TEXT NOT NULL,
                    started_at TEXT,
                    finished_at TEXT
                )
                """
            )
            async with db.execute("PRAGMA table_info(games)") as cursor:
                game_cols = {row[1] for row in await cursor.fetchall()}
            if "current_number" not in game_cols:
                await db.execute("ALTER TABLE games ADD COLUMN current_number INTEGER")
            if "round_responses" not in game_cols:
                await db.execute(
                    "ALTER TABLE games ADD COLUMN round_responses TEXT NOT NULL DEFAULT '[]'"
                )

            await db.execute(
                """
                CREATE TABLE IF NOT EXISTS game_players (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    game_id INTEGER NOT NULL,
                    user_id INTEGER NOT NULL,
                    bet_amount INTEGER NOT NULL,
                    card_json TEXT NOT NULL,
                    marked_json TEXT NOT NULL DEFAULT '[]',
                    pending_mark INTEGER,
                    card_message_id INTEGER,
                    joined_at TEXT NOT NULL,
                    UNIQUE(game_id, user_id)
                )
                """
            )
            async with db.execute("PRAGMA table_info(game_players)") as cursor:
                gp_cols = {row[1] for row in await cursor.fetchall()}
            if "pending_mark" not in gp_cols:
                await db.execute(
                    "ALTER TABLE game_players ADD COLUMN pending_mark INTEGER"
                )

            await db.execute(
                """
                CREATE TABLE IF NOT EXISTS bot_settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL,
                    label TEXT NOT NULL,
                    category TEXT NOT NULL
                )
                """
            )
            for key, (val, label, cat) in DEFAULT_SETTINGS.items():
                await db.execute(
                    """
                    INSERT OR IGNORE INTO bot_settings (key, value, label, category)
                    VALUES (?, ?, ?, ?)
                    """,
                    (key, val, label, cat),
                )

            await db.execute(
                """
                CREATE TABLE IF NOT EXISTS custom_functions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    response_text TEXT NOT NULL,
                    is_active INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL
                )
                """
            )
            await db.commit()

    async def get_user(self, user_id: int) -> Optional[dict[str, Any]]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                "SELECT * FROM users WHERE user_id = ?",
                (user_id,),
            ) as cursor:
                row = await cursor.fetchone()
                return dict(row) if row else None

    async def upsert_user_start(
        self,
        user_id: int,
        username: Optional[str],
        referred_by: Optional[int] = None,
    ) -> dict[str, Any]:
        """Foydalanuvchini /start bosganda bazaga qo'shadi yoki yangilaydi."""
        now = datetime.now(timezone.utc).isoformat()
        existing = await self.get_user(user_id)

        async with aiosqlite.connect(self.db_path) as db:
            if existing is None:
                valid_ref = (
                    referred_by
                    if referred_by is not None and referred_by != user_id
                    else None
                )
                await db.execute(
                    """
                    INSERT INTO users (user_id, username, referred_by, is_registered, created_at)
                    VALUES (?, ?, ?, 0, ?)
                    """,
                    (user_id, username, valid_ref, now),
                )
            else:
                await db.execute(
                    "UPDATE users SET username = ? WHERE user_id = ?",
                    (username, user_id),
                )
            await db.commit()

        user = await self.get_user(user_id)
        assert user is not None
        return user

    async def complete_registration(
        self,
        user_id: int,
        full_name: str,
        phone: str,
    ) -> None:
        """Ism-familiya va telefon raqamni saqlab, ro'yxatdan o'tishni yakunlaydi."""
        now = datetime.now(timezone.utc).isoformat()
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                """
                UPDATE users
                SET full_name = ?, phone = ?, is_registered = 1, registered_at = ?
                WHERE user_id = ?
                """,
                (full_name, phone, now, user_id),
            )
            await db.commit()

    async def get_referral_count(self, user_id: int) -> int:
        """Foydalanuvchi taklif qilgan va ro'yxatdan o'tgan do'stlar sonini qaytaradi."""
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute(
                """
                SELECT COUNT(*) FROM users
                WHERE referred_by = ? AND is_registered = 1
                """,
                (user_id,),
            ) as cursor:
                row = await cursor.fetchone()
                return int(row[0]) if row else 0

    async def get_stats(self) -> dict[str, int]:
        """Botning umumiy statistikasini qaytaradi."""
        today_prefix = datetime.now(timezone.utc).date().isoformat()
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute("SELECT COUNT(*) FROM users") as c1:
                total_started = int((await c1.fetchone())[0])

            async with db.execute(
                "SELECT COUNT(*) FROM users WHERE is_registered = 1"
            ) as c2:
                total_registered = int((await c2.fetchone())[0])

            async with db.execute(
                "SELECT COUNT(*) FROM users WHERE is_registered = 1 AND registered_at LIKE ?",
                (f"{today_prefix}%",),
            ) as c3:
                today_registered = int((await c3.fetchone())[0])

            async with db.execute(
                "SELECT COUNT(*) FROM users WHERE is_registered = 1 AND referred_by IS NOT NULL"
            ) as c4:
                total_referrals = int((await c4.fetchone())[0])

        return {
            "total_started": total_started,
            "total_registered": total_registered,
            "today_registered": today_registered,
            "total_referrals": total_referrals,
        }

    # --- Pending game helper ---

    async def set_pending_game(self, user_id: int, game_code: Optional[str]) -> None:
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                "UPDATE users SET pending_game = ? WHERE user_id = ?",
                (game_code, user_id),
            )
            await db.commit()

    # --- Game methods ---

    @staticmethod
    def _generate_game_code(length: int = 8) -> str:
        alphabet = string.ascii_uppercase + string.digits
        return "".join(secrets.choice(alphabet) for _ in range(length))

    @staticmethod
    def _parse_game_row(row: aiosqlite.Row) -> dict[str, Any]:
        d = dict(row)
        d["called_numbers"] = json.loads(d["called_numbers"])
        d["round_responses"] = json.loads(d.get("round_responses") or "[]")
        return d

    @staticmethod
    def _parse_player_row(row: aiosqlite.Row) -> dict[str, Any]:
        d = dict(row)
        d["card"] = json.loads(d["card_json"])
        d["marked"] = json.loads(d["marked_json"])
        return d

    async def create_game(self, host_id: int, min_bet: int) -> dict[str, Any]:
        now = datetime.now(timezone.utc).isoformat()
        code = self._generate_game_code()
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                """
                INSERT INTO games (code, host_id, min_bet, status, called_numbers, created_at)
                VALUES (?, ?, ?, 'waiting', '[]', ?)
                """,
                (code, host_id, min_bet, now),
            )
            await db.commit()
        game = await self.get_game_by_code(code)
        assert game is not None
        return game

    async def get_game_by_code(self, code: str) -> Optional[dict[str, Any]]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                "SELECT * FROM games WHERE code = ?",
                (code,),
            ) as cursor:
                row = await cursor.fetchone()
                return self._parse_game_row(row) if row else None

    async def get_game_by_id(self, game_id: int) -> Optional[dict[str, Any]]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                "SELECT * FROM games WHERE id = ?",
                (game_id,),
            ) as cursor:
                row = await cursor.fetchone()
                return self._parse_game_row(row) if row else None

    async def get_host_open_game(self, host_id: int) -> Optional[dict[str, Any]]:
        """Boshlovchining hozirda ochiq (waiting yoki active) o'yinini qaytaradi."""
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                """
                SELECT * FROM games
                WHERE host_id = ? AND status IN ('waiting', 'active')
                ORDER BY id DESC LIMIT 1
                """,
                (host_id,),
            ) as cursor:
                row = await cursor.fetchone()
                return self._parse_game_row(row) if row else None

    async def add_player_to_game(
        self,
        game_id: int,
        user_id: int,
        bet_amount: int,
        card: list[list[Optional[int]]],
    ) -> dict[str, Any]:
        now = datetime.now(timezone.utc).isoformat()
        card_json = json.dumps(card)
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                """
                INSERT INTO game_players (game_id, user_id, bet_amount, card_json, marked_json, joined_at)
                VALUES (?, ?, ?, ?, '[]', ?)
                """,
                (game_id, user_id, bet_amount, card_json, now),
            )
            await db.commit()
        player = await self.get_game_player(game_id, user_id)
        assert player is not None
        return player

    async def get_game_player(
        self, game_id: int, user_id: int
    ) -> Optional[dict[str, Any]]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                """
                SELECT gp.*, u.full_name, u.username
                FROM game_players gp
                JOIN users u ON u.user_id = gp.user_id
                WHERE gp.game_id = ? AND gp.user_id = ?
                """,
                (game_id, user_id),
            ) as cursor:
                row = await cursor.fetchone()
                return self._parse_player_row(row) if row else None

    async def get_game_players(self, game_id: int) -> list[dict[str, Any]]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                """
                SELECT gp.*, u.full_name, u.username
                FROM game_players gp
                JOIN users u ON u.user_id = gp.user_id
                WHERE gp.game_id = ?
                ORDER BY gp.id ASC
                """,
                (game_id,),
            ) as cursor:
                rows = await cursor.fetchall()
                return [self._parse_player_row(r) for r in rows]

    async def set_player_card_message_id(
        self, game_id: int, user_id: int, message_id: int
    ) -> None:
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                """
                UPDATE game_players SET card_message_id = ?
                WHERE game_id = ? AND user_id = ?
                """,
                (message_id, game_id, user_id),
            )
            await db.commit()

    async def start_game(self, game_id: int) -> None:
        now = datetime.now(timezone.utc).isoformat()
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                "UPDATE games SET status = 'active', started_at = ? WHERE id = ?",
                (now, game_id),
            )
            await db.commit()

    async def cancel_game(self, game_id: int) -> None:
        now = datetime.now(timezone.utc).isoformat()
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                "UPDATE games SET status = 'cancelled', finished_at = ? WHERE id = ?",
                (now, game_id),
            )
            await db.commit()

    async def finish_game(self, game_id: int, winner_id: int) -> None:
        now = datetime.now(timezone.utc).isoformat()
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                "UPDATE games SET status = 'finished', winner_id = ?, finished_at = ? WHERE id = ?",
                (winner_id, now, game_id),
            )
            await db.commit()

    async def add_called_number(self, game_id: int, number: int) -> list[int]:
        game = await self.get_game_by_id(game_id)
        if not game:
            return []
        called: list[int] = game["called_numbers"]
        if number not in called:
            called.append(number)
            async with aiosqlite.connect(self.db_path) as db:
                await db.execute(
                    """
                    UPDATE games
                    SET called_numbers = ?, current_number = ?, round_responses = '[]'
                    WHERE id = ?
                    """,
                    (json.dumps(called), number, game_id),
                )
                await db.execute(
                    "UPDATE game_players SET pending_mark = NULL WHERE game_id = ?",
                    (game_id,),
                )
                await db.commit()
        return called

    async def set_player_pending_mark(
        self, game_id: int, user_id: int, number: Optional[int]
    ) -> None:
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                "UPDATE game_players SET pending_mark = ? WHERE game_id = ? AND user_id = ?",
                (number, game_id, user_id),
            )
            await db.commit()

    async def add_round_response(self, game_id: int, user_id: int) -> list[int]:
        game = await self.get_game_by_id(game_id)
        if not game:
            return []
        responses: list[int] = game["round_responses"]
        if user_id not in responses:
            responses.append(user_id)
            async with aiosqlite.connect(self.db_path) as db:
                await db.execute(
                    "UPDATE games SET round_responses = ? WHERE id = ?",
                    (json.dumps(responses), game_id),
                )
                await db.commit()
        return responses

    async def clear_current_number(self, game_id: int) -> None:
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                "UPDATE games SET current_number = NULL, round_responses = '[]' WHERE id = ?",
                (game_id,),
            )
            await db.commit()

    async def mark_player_number(
        self, game_id: int, user_id: int, number: int
    ) -> list[int]:
        player = await self.get_game_player(game_id, user_id)
        if not player:
            return []
        marked: list[int] = player["marked"]
        if number not in marked:
            marked.append(number)
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                """
                UPDATE game_players
                SET marked_json = ?, pending_mark = NULL
                WHERE game_id = ? AND user_id = ?
                """,
                (json.dumps(marked), game_id, user_id),
            )
            await db.commit()
        return marked

    # --- Settings & Custom Functions ---

    async def get_setting(self, key: str) -> str:
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute(
                "SELECT value FROM bot_settings WHERE key = ?",
                (key,),
            ) as cursor:
                row = await cursor.fetchone()
                if row:
                    return str(row[0])
        return DEFAULT_SETTINGS.get(key, ("", "", ""))[0]

    async def get_settings_by_category(self, category: str) -> list[dict[str, Any]]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                "SELECT * FROM bot_settings WHERE category = ? ORDER BY rowid ASC",
                (category,),
            ) as cursor:
                return [dict(r) for r in await cursor.fetchall()]

    async def get_setting_row(self, key: str) -> Optional[dict[str, Any]]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                "SELECT * FROM bot_settings WHERE key = ?",
                (key,),
            ) as cursor:
                row = await cursor.fetchone()
                return dict(row) if row else None

    async def update_setting(self, key: str, value: str) -> None:
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                "UPDATE bot_settings SET value = ? WHERE key = ?",
                (value, key),
            )
            await db.commit()

    async def reset_setting(self, key: str) -> None:
        if key in DEFAULT_SETTINGS:
            await self.update_setting(key, DEFAULT_SETTINGS[key][0])

    async def get_custom_functions(self, only_active: bool = False) -> list[dict[str, Any]]:
        query = "SELECT * FROM custom_functions"
        if only_active:
            query += " WHERE is_active = 1"
        query += " ORDER BY id ASC"
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(query) as cursor:
                return [dict(r) for r in await cursor.fetchall()]

    async def get_custom_function(self, func_id: int) -> Optional[dict[str, Any]]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                "SELECT * FROM custom_functions WHERE id = ?",
                (func_id,),
            ) as cursor:
                row = await cursor.fetchone()
                return dict(row) if row else None

    async def get_custom_function_by_title(self, title: str) -> Optional[dict[str, Any]]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                "SELECT * FROM custom_functions WHERE title = ? AND is_active = 1 LIMIT 1",
                (title,),
            ) as cursor:
                row = await cursor.fetchone()
                return dict(row) if row else None

    async def create_custom_function(self, title: str, response_text: str) -> int:
        now = datetime.now(timezone.utc).isoformat()
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute(
                """
                INSERT INTO custom_functions (title, response_text, is_active, created_at)
                VALUES (?, ?, 1, ?)
                """,
                (title, response_text, now),
            )
            await db.commit()
            return int(cursor.lastrowid)

    async def update_custom_function(
        self,
        func_id: int,
        title: Optional[str] = None,
        response_text: Optional[str] = None,
        is_active: Optional[int] = None,
    ) -> None:
        async with aiosqlite.connect(self.db_path) as db:
            if title is not None:
                await db.execute(
                    "UPDATE custom_functions SET title = ? WHERE id = ?",
                    (title, func_id),
                )
            if response_text is not None:
                await db.execute(
                    "UPDATE custom_functions SET response_text = ? WHERE id = ?",
                    (response_text, func_id),
                )
            if is_active is not None:
                await db.execute(
                    "UPDATE custom_functions SET is_active = ? WHERE id = ?",
                    (is_active, func_id),
                )
            await db.commit()

    async def delete_custom_function(self, func_id: int) -> None:
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("DELETE FROM custom_functions WHERE id = ?", (func_id,))
            await db.commit()

    # --- User & Game Stats / Admin Queries ---

    async def get_user_game_stats(self, user_id: int) -> dict[str, int]:
        """Foydalanuvchining yakunlangan o'yinlardagi statistikasi (ishtirok, yutuq, yutqazish)."""
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                """
                SELECT g.id, g.winner_id, gp.bet_amount,
                       (SELECT COALESCE(SUM(gp2.bet_amount), 0)
                        FROM game_players gp2 WHERE gp2.game_id = g.id) AS total_pot
                FROM game_players gp
                JOIN games g ON g.id = gp.game_id
                WHERE gp.user_id = ? AND g.status = 'finished'
                """,
                (user_id,),
            ) as cursor:
                rows = await cursor.fetchall()

        games_played = len(rows)
        wins = 0
        losses = 0
        total_won = 0
        total_lost = 0

        for r in rows:
            if r["winner_id"] == user_id:
                wins += 1
                # G'olib boshqa o'yinchilardan oladigan sof yutuq = total_pot - o'zining tikkan summasi
                total_won += max(0, int(r["total_pot"]) - int(r["bet_amount"]))
            else:
                losses += 1
                total_lost += int(r["bet_amount"])

        return {
            "games_played": games_played,
            "wins": wins,
            "losses": losses,
            "total_won": total_won,
            "total_lost": total_lost,
        }

    async def get_users_page(self, offset: int = 0, limit: int = 8) -> list[dict[str, Any]]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                "SELECT * FROM users ORDER BY created_at DESC LIMIT ? OFFSET ?",
                (limit, offset),
            ) as cursor:
                return [dict(r) for r in await cursor.fetchall()]

    async def get_users_count(self) -> int:
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute("SELECT COUNT(*) FROM users") as c:
                return int((await c.fetchone())[0])

    async def get_all_user_ids(self) -> list[int]:
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute("SELECT user_id FROM users") as c:
                return [int(r[0]) for r in await c.fetchall()]

    async def get_games_count(self) -> int:
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute("SELECT COUNT(*) FROM games") as c:
                return int((await c.fetchone())[0])

    async def get_games_page(self, offset: int = 0, limit: int = 8) -> list[dict[str, Any]]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                """
                SELECT g.*, u.full_name AS host_name,
                       (SELECT COUNT(*) FROM game_players gp WHERE gp.game_id = g.id) AS players_count
                FROM games g
                LEFT JOIN users u ON u.user_id = g.host_id
                ORDER BY g.id DESC
                LIMIT ? OFFSET ?
                """,
                (limit, offset),
            ) as cursor:
                return [self._parse_game_row(r) for r in await cursor.fetchall()]

    async def get_game_full_details(self, game_id: int) -> Optional[dict[str, Any]]:
        game = await self.get_game_by_id(game_id)
        if not game:
            return None
        host = await self.get_user(game["host_id"])
        winner = await self.get_user(game["winner_id"]) if game.get("winner_id") else None
        players = await self.get_game_players(game_id)
        return {
            "game": game,
            "host": host,
            "winner": winner,
            "players": players,
        }
