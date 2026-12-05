import os
from dataclasses import dataclass
from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class Config:
    bot_token: str
    bot_username: str
    channel_id: int
    channel_username: str
    admin_ids: tuple[int, ...]
    db_path: str

    @property
    def channel_url(self) -> str:
        return f"https://t.me/{self.channel_username}"


def load_config() -> Config:
    bot_token = os.getenv("BOT_TOKEN", "").strip()
    if not bot_token:
        raise ValueError("BOT_TOKEN muhit o'zgaruvchisi topilmadi (.env faylini tekshiring).")

    bot_username = os.getenv("BOT_USERNAME", "Lappi2026_bot").strip().lstrip("@")
    channel_id_raw = os.getenv("CHANNEL_ID", "").strip()
    if not channel_id_raw:
        raise ValueError("CHANNEL_ID muhit o'zgaruvchisi topilmadi (.env faylini tekshiring).")

    channel_username = os.getenv("CHANNEL_USERNAME", "AzimbekDeveloper").strip().lstrip("@")
    admin_ids_raw = os.getenv("ADMIN_IDS", "8879006061").strip()
    admin_ids = tuple(
        int(x.strip()) for x in admin_ids_raw.split(",") if x.strip().isdigit()
    )
    db_path = os.getenv("DB_PATH", "bot.db").strip()

    return Config(
        bot_token=bot_token,
        bot_username=bot_username,
        channel_id=int(channel_id_raw),
        channel_username=channel_username,
        admin_ids=admin_ids,
        db_path=db_path,
    )
