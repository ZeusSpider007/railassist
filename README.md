# RailAssist

RailAssist is a personal Telegram bot for tracking Indian Railways journeys from PNR numbers. It is intentionally built for one user, one Telegram account, and one database.

## What It Does

- Accepts `/addpnr 1234567890` or a plain 10-digit PNR message.
- Validates the PNR and prevents duplicate tracking.
- Fetches journey details through a pluggable PNR provider.
- Stores train, station, timing, coach, seat, class, status, platform, delay, and update history.
- Sends journey-added confirmations, one-day reminders, two-hour reminders, thirty-minute reminders, daily 8:00 AM summaries, and status-change notifications.
- Keeps completed journeys for `/history` instead of deleting them.

## Architecture

```text
app/
  main.py                 FastAPI lifecycle, health/API routes, Telegram webhook
  config.py               Environment-based settings
  db.py                   SQLAlchemy engine/session setup
  models.py               Journey, update, and notification schema
  repositories.py         Database access and duplicate checks
  pnr/
    service.py            PNR validation, add, refresh, archive, dashboard logic
    providers/            Mock and generic HTTP PNR providers
  telegram/
    bot.py                python-telegram-bot application
    handlers.py           Telegram commands and plain PNR entry
    formatters.py         Notification/message formatting
    notifier.py           Outbound Telegram notifications
  reminders/
    service.py            Reminder and morning-summary sweeps
  monitoring/
    service.py            Periodic refresh and change notifications
  scheduler.py            APScheduler jobs
```

## Telegram Commands

- `/addpnr <pnr>` - Add a new PNR
- `/next` - Show next journey
- `/today` - Show today's journeys
- `/upcoming` - Show next 5 upcoming journeys
- `/week` - Show journeys in the next 7 days
- `/month` - Show journeys in the next 30 days
- `/pnr <pnr>` - View complete journey details
- `/refresh <pnr>` - Force a fresh PNR lookup
- `/delete <pnr>` - Stop tracking a PNR
- `/dashboard` - Show active/today/upcoming counts and next journey
- `/history` - Show completed journeys
- `/help` - Show command help

## PNR Data Provider

The project ships with:

- `PNR_PROVIDER=mock` for local development and smoke testing.
- `PNR_PROVIDER=http` for production, using a configurable HTTP endpoint.
- `PNR_PROVIDER=indianrailapi` for IndianRailAPI's PNR Check and Train Schedule endpoints.
- `PNR_PROVIDER=indianrail_official` for the official Indian Railways enquiry site with manual Telegram captcha.

Indian Railways PNR data is not exposed through a stable public official API for arbitrary third-party apps. IndianRailAPI documents a free test account, but their FAQ says it is only for testing with fixed inputs; live access requires activation. For production, use a legitimate PNR API provider and configure:

```env
PNR_PROVIDER=http
PNR_HTTP_ENDPOINT=https://provider.example.com/pnr/{pnr}
PNR_HTTP_METHOD=GET
PNR_HTTP_HEADERS_JSON={"Authorization":"Bearer your-token"}
```

For IndianRailAPI:

```env
PNR_PROVIDER=indianrailapi
INDIANRAILAPI_KEY=your-key
```

For the official Indian Railways enquiry flow:

```env
PNR_PROVIDER=indianrail_official
STATUS_REFRESH_ENABLED=false
```

When you send a PNR, the bot sends you the captcha image. Reply with the captcha answer, and the bot fetches and stores the real PNR response. This does not use OCR or captcha bypass.

The official PNR response may not include departure and arrival times. If timings are missing, RailAssist stores the PNR details and status, but exact reminder timing may require adding a separate train-schedule provider.

By default, RailAssist is configured for on-demand PNR fetching:

```env
STATUS_REFRESH_ENABLED=false
```

With this setting, the bot fetches real PNR data only when you add a PNR or run `/refresh <pnr>`. Reminders, morning summaries, and completion archival still run from the stored journey details.

The generic HTTP provider parses common response field names such as `trainNumber`, `trainName`, `journeyDate`, `boardingStation`, `destinationStation`, `departureTime`, `arrivalTime`, `coachNumber`, `seatNumber`, `currentStatus`, `platformNumber`, and passenger-list variants.

## Local Development

1. Create and activate a virtual environment.

   ```bash
   python3.12 -m venv .venv
   source .venv/bin/activate
   ```

2. Install dependencies.

   ```bash
   pip install -r requirements.txt
   ```

3. Create `.env`.

   ```bash
   cp .env.example .env
   ```

4. For local mock testing, set:

   ```env
   DATABASE_URL=sqlite:///./railassist.db
   PNR_PROVIDER=mock
   TELEGRAM_BOT_TOKEN=your-bot-token
   TELEGRAM_ADMIN_CHAT_ID=your-chat-id
   TELEGRAM_WEBHOOK_URL=
   ```

5. Run the app.

   ```bash
   uvicorn app.main:app --reload
   ```

If `TELEGRAM_WEBHOOK_URL` is empty, the bot uses Telegram polling. In production, prefer webhooks.

## Finding Your Telegram Chat ID

Start the app with `TELEGRAM_ADMIN_CHAT_ID` unset, send `/start` to the bot, and it will reply with your chat ID. Add that value to `.env` and restart.

## Docker

```bash
cp .env.example .env
docker compose up --build -d
```

The Compose file runs FastAPI plus PostgreSQL and exposes the app on port `8000`.

## Database Schema

`journeys`

- PNR, train number/name, journey date, boarding/destination stations
- departure/arrival time, coach, seat/berth, class
- passenger status, current booking status, platform, delay
- cancellation flag, lifecycle state, raw provider payload
- created/updated/last-fetched timestamps

`journey_updates`

- Field-level old/new values for status, schedule, coach, seat, platform, and cancellation changes.

`notification_logs`

- Sent reminder and summary dedupe records so restarts do not send duplicate alerts.

## Operational Notes

- Completed journeys are marked `completed` after arrival plus `COMPLETION_GRACE_HOURS`.
- `/delete <pnr>` marks a journey as deleted and excludes it from reminders/history.
- The status monitor refreshes active journeys every `REFRESH_INTERVAL_MINUTES`.
- If `STATUS_REFRESH_ENABLED=false`, automatic PNR refresh is disabled and refresh happens only on `/addpnr` and `/refresh`.
- The reminder sweep runs every `REMINDER_SWEEP_SECONDS`.
- The daily summary runs at `DAILY_SUMMARY_HOUR:DAILY_SUMMARY_MINUTE` in `SCHEDULER_TIMEZONE`.

See [DEPLOYMENT.md](DEPLOYMENT.md) for cloud deployment steps.

For a no-local-database, free-cloud-first setup, see [FREE_CLOUD_SETUP.md](FREE_CLOUD_SETUP.md).
