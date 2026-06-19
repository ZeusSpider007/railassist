from app.config import Settings
from app.scheduler import build_scheduler


class DummyReminderService:
    async def send_due_reminders(self):
        return 0

    async def send_morning_summary(self):
        return False


class DummyMonitorService:
    async def refresh_and_notify(self):
        return 0


class DummyPNRService:
    async def mark_completed_journeys(self):
        return 0


def test_scheduler_disables_status_monitor_by_default() -> None:
    scheduler = build_scheduler(
        Settings(status_refresh_enabled=False),
        DummyReminderService(),
        DummyMonitorService(),
        DummyPNRService(),
    )

    assert scheduler.get_job("status_monitor") is None


def test_scheduler_adds_status_monitor_when_enabled() -> None:
    scheduler = build_scheduler(
        Settings(status_refresh_enabled=True),
        DummyReminderService(),
        DummyMonitorService(),
        DummyPNRService(),
    )

    assert scheduler.get_job("status_monitor") is not None
