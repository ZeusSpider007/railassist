import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from telegram import Update
from telegram.ext import Application

from app.config import Settings, get_settings
from app.db import SessionLocal, init_db
from app.error_tracking import init_error_tracking
from app.exceptions import InvalidPNRError, JourneyNotFoundError
from app.logging_config import configure_logging
from app.monitoring.service import StatusMonitorService
from app.pnr.providers.factory import create_pnr_provider
from app.pnr.service import PNRService
from app.reminders.service import ReminderService
from app.scheduler import build_scheduler
from app.telegram.bot import build_telegram_application
from app.telegram.notifier import NullNotifier, TelegramNotifier

settings = get_settings()
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    configure_logging(settings)
    init_error_tracking(settings)
    init_db()

    provider = create_pnr_provider(settings)
    pnr_service = PNRService(SessionLocal, provider, settings)

    telegram_application: Application | None = None
    polling_started = False
    notifier = NullNotifier()

    if settings.telegram_bot_token:
        telegram_application = build_telegram_application(settings, pnr_service)
        await telegram_application.initialize()
        await telegram_application.start()
        notifier = TelegramNotifier(telegram_application.bot, settings)

        if settings.telegram_webhook_full_url:
            await telegram_application.bot.set_webhook(
                url=settings.telegram_webhook_full_url,
                secret_token=settings.telegram_webhook_secret,
            )
            logger.info("telegram_webhook_configured")
        elif telegram_application.updater:
            await telegram_application.updater.start_polling()
            polling_started = True
            logger.info("telegram_polling_started")
    else:
        logger.warning("telegram_bot_token_missing")

    reminder_service = ReminderService(SessionLocal, notifier, settings)
    monitor_service = StatusMonitorService(pnr_service, notifier)
    scheduler = build_scheduler(settings, reminder_service, monitor_service, pnr_service)
    scheduler.start()

    app.state.settings = settings
    app.state.pnr_service = pnr_service
    app.state.reminder_service = reminder_service
    app.state.monitor_service = monitor_service
    app.state.telegram_application = telegram_application
    app.state.scheduler = scheduler

    try:
        yield
    finally:
        scheduler.shutdown(wait=False)

        if telegram_application:
            if polling_started and telegram_application.updater:
                await telegram_application.updater.stop()
            if settings.telegram_webhook_full_url:
                await telegram_application.bot.delete_webhook()
            await telegram_application.stop()
            await telegram_application.shutdown()


def create_app() -> FastAPI:
    app = FastAPI(title=settings.app_name, lifespan=lifespan)

    @app.get("/health")
    async def health() -> dict:
        return {
            "status": "ok",
            "app": settings.app_name,
            "environment": settings.environment,
            "telegram_enabled": bool(settings.telegram_bot_token),
            "pnr_provider": settings.pnr_provider,
            "status_refresh_enabled": settings.status_refresh_enabled,
        }

    @app.post("/cron/all")
    async def cron_all(request: Request) -> dict:
        _ensure_cron_authorized(request)
        reminder_service: ReminderService = app.state.reminder_service
        monitor_service: StatusMonitorService = app.state.monitor_service
        service: PNRService = app.state.pnr_service

        completed_count = await service.mark_completed_journeys()
        sent_reminders = await reminder_service.send_due_reminders()
        sent_status_updates = 0
        status_refresh_skipped = not settings.status_refresh_enabled
        if settings.status_refresh_enabled:
            sent_status_updates = await monitor_service.refresh_and_notify()
        morning_summary_sent = await reminder_service.send_morning_summary()

        return {
            "ok": True,
            "completed_journeys": completed_count,
            "sent_reminders": sent_reminders,
            "sent_status_updates": sent_status_updates,
            "status_refresh_skipped": status_refresh_skipped,
            "morning_summary_sent": morning_summary_sent,
        }

    @app.post("/cron/reminders")
    async def cron_reminders(request: Request) -> dict:
        _ensure_cron_authorized(request)
        reminder_service: ReminderService = app.state.reminder_service
        sent_count = await reminder_service.send_due_reminders()
        return {"ok": True, "sent_reminders": sent_count}

    @app.post("/cron/status")
    async def cron_status(request: Request) -> dict:
        _ensure_cron_authorized(request)
        if not settings.status_refresh_enabled:
            return {"ok": True, "sent_status_updates": 0, "status_refresh_skipped": True}
        monitor_service: StatusMonitorService = app.state.monitor_service
        sent_count = await monitor_service.refresh_and_notify()
        return {"ok": True, "sent_status_updates": sent_count, "status_refresh_skipped": False}

    @app.post("/cron/completion")
    async def cron_completion(request: Request) -> dict:
        _ensure_cron_authorized(request)
        service: PNRService = app.state.pnr_service
        completed_count = await service.mark_completed_journeys()
        return {"ok": True, "completed_journeys": completed_count}

    @app.post("/cron/morning-summary")
    async def cron_morning_summary(request: Request) -> dict:
        _ensure_cron_authorized(request)
        reminder_service: ReminderService = app.state.reminder_service
        sent = await reminder_service.send_morning_summary()
        return {"ok": True, "morning_summary_sent": sent}

    @app.post(settings.telegram_webhook_path)
    async def telegram_webhook(request: Request) -> dict:
        telegram_application: Application | None = request.app.state.telegram_application
        if not telegram_application:
            raise HTTPException(status_code=503, detail="Telegram bot is not configured.")

        if settings.telegram_webhook_secret:
            secret = request.headers.get("X-Telegram-Bot-Api-Secret-Token")
            if secret != settings.telegram_webhook_secret:
                raise HTTPException(status_code=403, detail="Invalid Telegram webhook secret.")

        payload = await request.json()
        update = Update.de_json(payload, telegram_application.bot)
        await telegram_application.process_update(update)
        return {"ok": True}

    @app.get("/journeys/today")
    async def api_today() -> list[dict]:
        service: PNRService = app.state.pnr_service
        return [journey.model_dump(mode="json") for journey in service.today_journeys()]

    @app.get("/journeys/upcoming")
    async def api_upcoming(limit: int = 5) -> list[dict]:
        service: PNRService = app.state.pnr_service
        return [journey.model_dump(mode="json") for journey in service.upcoming_journeys(limit=limit)]

    @app.get("/journeys/{pnr}")
    async def api_journey(pnr: str) -> dict:
        service: PNRService = app.state.pnr_service
        try:
            return service.get_pnr(pnr).model_dump(mode="json")
        except InvalidPNRError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except JourneyNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    return app


def _ensure_cron_authorized(request: Request) -> None:
    if not settings.cron_secret:
        raise HTTPException(status_code=503, detail="CRON_SECRET is not configured.")

    authorization = request.headers.get("Authorization", "")
    bearer = authorization.removeprefix("Bearer ").strip()
    query_secret = request.query_params.get("secret")

    if settings.cron_secret not in {bearer, query_secret}:
        raise HTTPException(status_code=403, detail="Invalid cron secret.")


app = create_app()
