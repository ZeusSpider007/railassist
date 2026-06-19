import logging
from io import BytesIO

from telegram import Update
from telegram.ext import ContextTypes

from app.exceptions import InvalidPNRError, JourneyNotFoundError, PNRNotFoundError, PNRProviderError
from app.pnr.service import PNRService
from app.telegram.formatters import (
    INVALID_PNR_MESSAGE,
    format_dashboard,
    format_duplicate_journey,
    format_journey_added,
    format_journey_details,
    format_journey_list,
    format_refresh_result,
    help_text,
)

logger = logging.getLogger(__name__)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await _ensure_admin(update, context):
        return
    await update.effective_message.reply_text(help_text())


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await _ensure_admin(update, context):
        return
    await update.effective_message.reply_text(help_text())


async def add_pnr(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await _ensure_admin(update, context):
        return
    await _process_pnr(update, context, _first_arg(context))


async def text_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await _ensure_admin(update, context):
        return

    text = (update.effective_message.text or "").strip()
    if context.user_data.get("pending_pnr_challenge"):
        await _complete_manual_captcha(update, context, text)
        return

    if text.isdigit():
        await _process_pnr(update, context, text)
    else:
        await update.effective_message.reply_text(INVALID_PNR_MESSAGE)


async def next_journey(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await _ensure_admin(update, context):
        return
    service = _service(context)
    journey = service.next_journey()
    if not journey:
        await update.effective_message.reply_text("No upcoming journeys found.")
        return
    await update.effective_message.reply_text(format_journey_details(journey, title="🚆 Next Journey"))


async def today(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await _ensure_admin(update, context):
        return
    journeys = _service(context).today_journeys()
    await update.effective_message.reply_text(format_journey_list("🚆 Today's Journeys", journeys))


async def upcoming(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await _ensure_admin(update, context):
        return
    journeys = _service(context).upcoming_journeys(limit=5)
    await update.effective_message.reply_text(format_journey_list("🚆 Upcoming Journeys", journeys))


async def week(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await _ensure_admin(update, context):
        return
    journeys = _service(context).week_journeys()
    await update.effective_message.reply_text(format_journey_list("🚆 Next 7 Days", journeys))


async def month(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await _ensure_admin(update, context):
        return
    journeys = _service(context).month_journeys()
    await update.effective_message.reply_text(format_journey_list("🚆 Next 30 Days", journeys))


async def view_pnr(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await _ensure_admin(update, context):
        return
    pnr = _first_arg(context)
    try:
        journey = _service(context).get_pnr(pnr)
    except InvalidPNRError:
        await update.effective_message.reply_text(INVALID_PNR_MESSAGE)
        return
    except JourneyNotFoundError as exc:
        await update.effective_message.reply_text(str(exc))
        return
    await update.effective_message.reply_text(format_journey_details(journey))


async def refresh(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await _ensure_admin(update, context):
        return
    pnr = _first_arg(context)
    if _is_manual_captcha_provider(context):
        await _start_manual_captcha(update, context, pnr, mode="refresh")
        return

    try:
        result = await _service(context).refresh_pnr(pnr)
    except InvalidPNRError:
        await update.effective_message.reply_text(INVALID_PNR_MESSAGE)
        return
    except JourneyNotFoundError as exc:
        await update.effective_message.reply_text(str(exc))
        return
    except PNRProviderError as exc:
        logger.exception("manual_refresh_provider_failed")
        await update.effective_message.reply_text(f"PNR lookup failed.\n\n{exc}")
        return
    await update.effective_message.reply_text(format_refresh_result(result))


async def delete(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await _ensure_admin(update, context):
        return
    pnr = _first_arg(context)
    try:
        journey = _service(context).delete_pnr(pnr)
    except InvalidPNRError:
        await update.effective_message.reply_text(INVALID_PNR_MESSAGE)
        return
    except JourneyNotFoundError as exc:
        await update.effective_message.reply_text(str(exc))
        return
    await update.effective_message.reply_text(f"Tracking stopped for PNR {journey.pnr}.")


async def dashboard(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await _ensure_admin(update, context):
        return
    settings = context.application.bot_data["settings"]
    data = _service(context).dashboard()
    await update.effective_message.reply_text(format_dashboard(data, settings.scheduler_timezone))


async def history(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await _ensure_admin(update, context):
        return
    journeys = _service(context).history(limit=20)
    await update.effective_message.reply_text(format_journey_list("🗂 Journey History", journeys))


async def _process_pnr(update: Update, context: ContextTypes.DEFAULT_TYPE, pnr: str | None) -> None:
    if _is_manual_captcha_provider(context):
        await _start_manual_captcha(update, context, pnr, mode="add")
        return

    try:
        result = await _service(context).add_pnr(pnr or "")
    except InvalidPNRError:
        await update.effective_message.reply_text(INVALID_PNR_MESSAGE)
        return
    except PNRNotFoundError:
        await update.effective_message.reply_text("PNR was not found. Please verify the number and try again.")
        return
    except PNRProviderError as exc:
        logger.exception("pnr_lookup_failed")
        await update.effective_message.reply_text(f"PNR lookup failed.\n\n{exc}")
        return
    except Exception:
        logger.exception("add_pnr_failed")
        await update.effective_message.reply_text("Something went wrong while adding this PNR.")
        return

    if result.created:
        await update.effective_message.reply_text(format_journey_added(result.journey))
    else:
        await update.effective_message.reply_text(format_duplicate_journey(result.journey))


async def _start_manual_captcha(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
    pnr: str | None,
    *,
    mode: str,
) -> None:
    try:
        pnr = _validate_pnr_for_handler(pnr)
    except InvalidPNRError:
        await update.effective_message.reply_text(INVALID_PNR_MESSAGE)
        return

    service = _service(context)
    if mode == "add":
        existing = service.find_existing_journey(pnr)
        if existing:
            await update.effective_message.reply_text(format_duplicate_journey(existing))
            return
    else:
        try:
            service.get_pnr(pnr)
        except JourneyNotFoundError as exc:
            await update.effective_message.reply_text(str(exc))
            return

    provider = service.provider
    try:
        challenge = await provider.start_challenge(pnr)
    except Exception as exc:
        logger.exception("manual_captcha_start_failed")
        await update.effective_message.reply_text(f"Could not fetch captcha from Indian Railways.\n\n{exc}")
        return

    context.user_data["pending_pnr_challenge"] = {
        "session_id": challenge.session_id,
        "pnr": pnr,
        "mode": mode,
    }

    image = BytesIO(challenge.image_bytes)
    image.name = "captcha.png"
    await update.effective_message.reply_photo(
        photo=image,
        caption=(
            "Indian Railways captcha required.\n\n"
            f"PNR: {pnr}\n\n"
            "Reply with the captcha answer only."
        ),
    )


async def _complete_manual_captcha(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
    captcha_answer: str,
) -> None:
    pending = context.user_data.get("pending_pnr_challenge")
    if not pending:
        return

    provider = _service(context).provider
    try:
        details = await provider.complete_challenge(pending["session_id"], captcha_answer)
    except PNRNotFoundError:
        context.user_data.pop("pending_pnr_challenge", None)
        await update.effective_message.reply_text("PNR was not found. Please verify the number and try again.")
        return
    except PNRProviderError as exc:
        context.user_data.pop("pending_pnr_challenge", None)
        await update.effective_message.reply_text(str(exc))
        return
    except Exception as exc:
        context.user_data.pop("pending_pnr_challenge", None)
        logger.exception("manual_captcha_complete_failed")
        await update.effective_message.reply_text(f"PNR lookup failed.\n\n{exc}")
        return

    context.user_data.pop("pending_pnr_challenge", None)

    if pending.get("mode") == "refresh":
        try:
            result = _service(context).refresh_with_details(details)
        except JourneyNotFoundError as exc:
            await update.effective_message.reply_text(str(exc))
            return
        await update.effective_message.reply_text(format_refresh_result(result))
        return

    result = _service(context).add_details(details)
    if result.created:
        await update.effective_message.reply_text(format_journey_added(result.journey))
    else:
        await update.effective_message.reply_text(format_duplicate_journey(result.journey))


def _service(context: ContextTypes.DEFAULT_TYPE) -> PNRService:
    return context.application.bot_data["pnr_service"]


def _first_arg(context: ContextTypes.DEFAULT_TYPE) -> str | None:
    return context.args[0] if context.args else None


def _validate_pnr_for_handler(pnr: str | None) -> str:
    from app.pnr.service import validate_pnr

    return validate_pnr(pnr or "")


def _is_manual_captcha_provider(context: ContextTypes.DEFAULT_TYPE) -> bool:
    return hasattr(_service(context).provider, "start_challenge")


async def _ensure_admin(update: Update, context: ContextTypes.DEFAULT_TYPE) -> bool:
    settings = context.application.bot_data["settings"]
    chat = update.effective_chat
    message = update.effective_message

    if not chat or not message:
        return False

    if settings.telegram_admin_chat_id is None:
        await message.reply_text(
            "RailAssist is not linked to an admin chat yet.\n\n"
            f"Your Telegram chat ID is: {chat.id}\n\n"
            "Set TELEGRAM_ADMIN_CHAT_ID to this value and restart the app."
        )
        return False

    if chat.id != settings.telegram_admin_chat_id:
        logger.warning("unauthorized_telegram_chat", extra={"chat_id": chat.id})
        await message.reply_text("Unauthorized.")
        return False

    return True
