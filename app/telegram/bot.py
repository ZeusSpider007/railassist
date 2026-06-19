from telegram.ext import Application, CommandHandler, MessageHandler, filters

from app.config import Settings
from app.pnr.service import PNRService
from app.telegram import handlers


def build_telegram_application(settings: Settings, pnr_service: PNRService) -> Application:
    if not settings.telegram_bot_token:
        raise RuntimeError("TELEGRAM_BOT_TOKEN is required to start the Telegram bot.")

    application = Application.builder().token(settings.telegram_bot_token).build()
    application.bot_data["settings"] = settings
    application.bot_data["pnr_service"] = pnr_service

    application.add_handler(CommandHandler("start", handlers.start))
    application.add_handler(CommandHandler("help", handlers.help_command))
    application.add_handler(CommandHandler("addpnr", handlers.add_pnr))
    application.add_handler(CommandHandler("next", handlers.next_journey))
    application.add_handler(CommandHandler("today", handlers.today))
    application.add_handler(CommandHandler("upcoming", handlers.upcoming))
    application.add_handler(CommandHandler("week", handlers.week))
    application.add_handler(CommandHandler("month", handlers.month))
    application.add_handler(CommandHandler("pnr", handlers.view_pnr))
    application.add_handler(CommandHandler("refresh", handlers.refresh))
    application.add_handler(CommandHandler("delete", handlers.delete))
    application.add_handler(CommandHandler("dashboard", handlers.dashboard))
    application.add_handler(CommandHandler("history", handlers.history))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handlers.text_message))

    return application
