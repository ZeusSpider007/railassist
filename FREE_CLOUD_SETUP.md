# 100% Free Cloud Setup

This setup keeps RailAssist off your laptop:

- App: Koyeb free web service
- Database: Neon free PostgreSQL
- Scheduler wakeups: cron-job.org free cron job
- Interface: Telegram bot

Your laptop is only used once to upload/deploy the code. After that, you add PNRs from Telegram.

## Honest PNR API Note

I could not verify a legitimate, official, production-grade, totally free IRCTC PNR API.

IndianRailAPI is a legitimate third-party railway API service and documents PNR Check and Train Schedule endpoints. Their FAQ says test accounts are 100% free, but only for testing with fixed inputs; live API access requires account activation and payment.

Sources:

- IndianRailAPI PNR Check: https://indianrailapi.com/api-collection/pnr-check
- IndianRailAPI Train Schedule: https://indianrailapi.com/api-collection/train-schedule
- IndianRailAPI FAQ: https://indianrailapi.com/frequently-asked-question

The app now supports `PNR_PROVIDER=indianrail_official`, which uses the official Indian Railways enquiry site and asks you to solve the captcha in Telegram. It does not use the OCR/captcha-bypass part of the GitHub project.

The app also supports `PNR_PROVIDER=indianrailapi`, but for that path you need a working IndianRailAPI key or another legitimate provider.

To reduce API usage, the default production mode is on-demand:

```env
STATUS_REFRESH_ENABLED=false
```

With this, the app fetches PNR details only when you send a new PNR or run `/refresh <pnr>`. It does not repeatedly poll the PNR provider in the background.

## Step 1: Create Telegram Bot

1. Open Telegram.
2. Search for `@BotFather`.
3. Send:

   ```text
   /newbot
   ```

4. Copy the bot token.

## Step 2: Get Your Telegram Chat ID

The easiest path:

1. Temporarily deploy with `TELEGRAM_ADMIN_CHAT_ID` empty.
2. Send `/start` to your bot.
3. The bot replies with your chat ID.
4. Add that value to `TELEGRAM_ADMIN_CHAT_ID`.
5. Redeploy/restart.

If you prefer not to deploy twice, use a Telegram chat-ID helper bot, but the built-in flow is safer.

## Step 3: Create Free Neon Postgres

1. Go to https://neon.com.
2. Sign up.
3. Create a new project.
4. Open **Connection details**.
5. Copy the pooled PostgreSQL connection string.
6. Make sure it starts with:

   ```text
   postgresql://
   ```

7. For RailAssist, change it to:

   ```text
   postgresql+psycopg://...
   ```

8. Keep `?sslmode=require` at the end.

Example:

```env
DATABASE_URL=postgresql+psycopg://user:password@ep-example-pooler.region.aws.neon.tech/dbname?sslmode=require
```

## Step 4: Push Code To GitHub

Create a GitHub repo and push this project.

```bash
git init
git add .
git commit -m "Initial RailAssist app"
git branch -M main
git remote add origin https://github.com/YOUR_USERNAME/railassist.git
git push -u origin main
```

## Step 5: Deploy App On Koyeb Free

1. Go to https://www.koyeb.com.
2. Create an account.
3. Create a new **Web Service**.
4. Choose your GitHub repo.
5. Runtime: Dockerfile.
6. Port: `8000`.
7. Region: choose the free-supported region.
8. Add environment variables from the next section.
9. Deploy.

Koyeb gives you a public URL like:

```text
https://railassist-yourname.koyeb.app
```

Use that as `TELEGRAM_WEBHOOK_URL`.

## Step 6: Set Environment Variables On Koyeb

Use these values:

```env
APP_NAME=RailAssist
ENVIRONMENT=production
LOG_LEVEL=INFO
DATABASE_URL=postgresql+psycopg://YOUR_NEON_CONNECTION_STRING
SCHEDULER_TIMEZONE=Asia/Kolkata
STATUS_REFRESH_ENABLED=false
REFRESH_INTERVAL_MINUTES=30
REMINDER_SWEEP_SECONDS=60
DAILY_SUMMARY_HOUR=8
DAILY_SUMMARY_MINUTE=0
COMPLETION_GRACE_HOURS=4
CRON_SECRET=make-a-long-random-secret
TELEGRAM_BOT_TOKEN=your-botfather-token
TELEGRAM_ADMIN_CHAT_ID=
TELEGRAM_WEBHOOK_URL=https://your-koyeb-app.koyeb.app
TELEGRAM_WEBHOOK_PATH=/telegram/webhook
TELEGRAM_WEBHOOK_SECRET=make-another-long-random-secret
PNR_PROVIDER=indianrail_official
```

Use `PNR_PROVIDER=indianrail_official` for real on-demand PNR fetch without a paid third-party API. When you add a PNR, the bot sends a captcha image; reply with the answer to complete the fetch.

For a pure infrastructure test without calling Indian Railways, use:

```env
PNR_PROVIDER=mock
```

After you have a real provider:

```env
PNR_PROVIDER=indianrail_official
```

Or, if you get an IndianRailAPI key:

```env
PNR_PROVIDER=indianrailapi
INDIANRAILAPI_KEY=your-key
```

or:

```env
PNR_PROVIDER=http
PNR_HTTP_ENDPOINT=https://provider.example.com/pnr/{pnr}
PNR_HTTP_METHOD=GET
PNR_HTTP_HEADERS_JSON={"Authorization":"Bearer your-token"}
```

## Step 7: Add cron-job.org Wakeup

Free web services can sleep. The app has protected cron endpoints so cron-job.org can wake it and run reminder/completion work. With `STATUS_REFRESH_ENABLED=false`, this cron job will not call the PNR provider.

1. Go to https://cron-job.org.
2. Create a free account.
3. Create a cron job.
4. URL:

   ```text
   https://your-koyeb-app.koyeb.app/cron/all
   ```

5. Method: `POST`.
6. Schedule: every 5 minutes.
7. Add HTTP header:

   ```text
   Authorization: Bearer your-CRON_SECRET-value
   ```

8. Save.
9. Run a test execution.

The response should look like:

```json
{
  "ok": true,
  "completed_journeys": 0,
  "sent_reminders": 0,
  "sent_status_updates": 0,
  "morning_summary_sent": false
}
```

## Step 8: Test The Bot

1. Open your Telegram bot.
2. Send:

   ```text
   /start
   ```

3. If `TELEGRAM_ADMIN_CHAT_ID` is empty, copy the chat ID from the reply.
4. Add it to Koyeb environment variables.
5. Redeploy.
6. Send:

   ```text
   1234567890
   ```

With `PNR_PROVIDER=indianrail_official`, you should receive a captcha image. Reply with the captcha answer only. If the PNR is valid and the captcha is correct, the journey is stored in Neon.

With `PNR_PROVIDER=mock`, you get a fake Mumbai/Pune journey for testing only.

Then test:

```text
/dashboard
/next
/today
/upcoming
/pnr 1234567890
/refresh 1234567890
/delete 1234567890
```

## Step 9: Test Cron

In cron-job.org, manually run the `/cron/all` job.

Then open Koyeb logs. You should see the request hit the app and a JSON response.

## What Will Be Free

- Neon database: free plan
- Koyeb web service: free web service
- cron-job.org: free cron scheduling
- Telegram bot: free

## What May Not Be Free

Real PNR lookup is the hard part. A fully legitimate PNR provider may require a paid API key even if you fetch only on demand. The rest of the app can stay free.
