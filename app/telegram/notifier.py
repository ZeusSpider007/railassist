import logging

from telegram import Bot
from telegram.error import TelegramError

from app.config import Settings

logger = logging.getLogger(__name__)


class TelegramNotifier:
    def __init__(self, bot: Bot, settings: Settings) -> None:
        self.bot = bot
        self.settings = settings

    async def send_message(self, text: str) -> bool:
        if not self.settings.telegram_admin_chat_id:
            logger.warning("telegram_admin_chat_id_missing")
            return False

        try:
            await self.bot.send_message(
                chat_id=self.settings.telegram_admin_chat_id,
                text=text,
                disable_web_page_preview=True,
            )
            return True
        except TelegramError:
            logger.exception("telegram_notification_failed")
            return False


class NullNotifier:
    async def send_message(self, text: str) -> bool:
        logger.info("notification_skipped_telegram_disabled")
        return False
