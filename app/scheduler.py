from zoneinfo import ZoneInfo

from apscheduler.schedulers.asyncio import AsyncIOScheduler

from app.config import Settings
from app.monitoring.service import StatusMonitorService
from app.pnr.service import PNRService
from app.reminders.service import ReminderService


def build_scheduler(
    settings: Settings,
    reminder_service: ReminderService,
    monitor_service: StatusMonitorService,
    pnr_service: PNRService,
) -> AsyncIOScheduler:
    scheduler = AsyncIOScheduler(timezone=ZoneInfo(settings.scheduler_timezone))

    scheduler.add_job(
        reminder_service.send_due_reminders,
        trigger="interval",
        seconds=settings.reminder_sweep_seconds,
        id="reminder_sweep",
        max_instances=1,
        coalesce=True,
        replace_existing=True,
    )
    if settings.status_refresh_enabled:
        scheduler.add_job(
            monitor_service.refresh_and_notify,
            trigger="interval",
            minutes=settings.refresh_interval_minutes,
            id="status_monitor",
            max_instances=1,
            coalesce=True,
            replace_existing=True,
        )
    scheduler.add_job(
        pnr_service.mark_completed_journeys,
        trigger="interval",
        hours=1,
        id="completion_sweep",
        max_instances=1,
        coalesce=True,
        replace_existing=True,
    )
    scheduler.add_job(
        reminder_service.send_morning_summary,
        trigger="cron",
        hour=settings.daily_summary_hour,
        minute=settings.daily_summary_minute,
        id="morning_summary",
        max_instances=1,
        coalesce=True,
        replace_existing=True,
    )

    return scheduler
