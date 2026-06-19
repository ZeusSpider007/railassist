import logging

from app.pnr.service import PNRService
from app.telegram.formatters import format_status_change

logger = logging.getLogger(__name__)


class StatusMonitorService:
    def __init__(self, pnr_service: PNRService, notifier) -> None:
        self.pnr_service = pnr_service
        self.notifier = notifier

    async def refresh_and_notify(self) -> int:
        results = await self.pnr_service.refresh_active_journeys()
        sent_count = 0

        for result in results:
            if result.error or not result.journey:
                continue
            for change in result.changes:
                text = format_status_change(result.journey, change)
                if text and await self.notifier.send_message(text):
                    sent_count += 1

        if sent_count:
            logger.info("status_change_notifications_sent")
        return sent_count
