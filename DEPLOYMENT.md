# RailAssist Deployment Guide

RailAssist is designed to run continuously in the cloud. Once deployed with a Telegram token, admin chat ID, database, and real PNR provider, you only need to send PNRs to the bot.

For a 100% free setup using Koyeb, Neon, and cron-job.org, start with [FREE_CLOUD_SETUP.md](FREE_CLOUD_SETUP.md).

## Required Production Environment

```env
ENVIRONMENT=production
DATABASE_URL=postgresql+psycopg://user:password@host:5432/railassist
TELEGRAM_BOT_TOKEN=...
TELEGRAM_ADMIN_CHAT_ID=...
TELEGRAM_WEBHOOK_URL=https://your-public-domain.example
TELEGRAM_WEBHOOK_SECRET=...
PNR_PROVIDER=http
PNR_HTTP_ENDPOINT=...
PNR_HTTP_METHOD=GET
PNR_HTTP_HEADERS_JSON={...}
SCHEDULER_TIMEZONE=Asia/Kolkata
STATUS_REFRESH_ENABLED=false
```

Use a random `TELEGRAM_WEBHOOK_SECRET`; Telegram will send it in the webhook header and the app rejects mismatches.

## VPS / Docker Server

1. Install Docker and Docker Compose.
2. Copy the project to the server.
3. Create `.env` from `.env.example`.
4. Point `TELEGRAM_WEBHOOK_URL` to your HTTPS domain.
5. Start the stack.

   ```bash
   docker compose up --build -d
   ```

6. Put Nginx, Caddy, or a cloud load balancer in front of port `8000` with HTTPS.
7. Check health:

   ```bash
   curl https://your-domain.example/health
   ```

## Railway

1. Create a Railway project from this repository.
2. Add a PostgreSQL database plugin.
3. Set `DATABASE_URL` to Railway's Postgres connection string.
4. Set all Telegram and PNR provider variables.
5. Set `TELEGRAM_WEBHOOK_URL` to the Railway public app URL.
6. Deploy with the default Dockerfile.
7. Use `/health` as the health check path.

## Render

1. Create a new Web Service from this repository.
2. Choose Docker runtime.
3. Add a Render PostgreSQL instance.
4. Set `DATABASE_URL`, Telegram variables, and PNR provider variables.
5. Set `TELEGRAM_WEBHOOK_URL` to the Render service URL.
6. Set health check path to `/health`.

## Plain Python Process

For a managed VM or process manager:

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Use systemd or another supervisor to keep the process running.

## Webhook vs Polling

- If `TELEGRAM_WEBHOOK_URL` is set, RailAssist configures a Telegram webhook at startup.
- If `TELEGRAM_WEBHOOK_URL` is empty, RailAssist uses long polling.

Use webhooks for Render, Railway, and VPS deployments with HTTPS.

## Backups

For PostgreSQL, schedule a daily dump:

```bash
pg_dump "$DATABASE_URL" > railassist-$(date +%F).sql
```

The `journeys` table contains active, completed, cancelled, and deleted records. Completed journeys are retained for `/history`.
