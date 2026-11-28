# IRONMAN registration monitor (Jesolo · Málaga · Hradec Králové)

Runs on GitHub's servers every hour (free), with no laptop involved. It sends a Telegram
and/or WhatsApp message when a race's registration status changes, and
loudly when it becomes OPEN. It does **not** need your IRONMAN login.

## Setup (about 10 minutes)

### 1. Telegram bot
1. In Telegram, open **@BotFather**, send `/newbot`, follow the prompts, then copy the **bot token**.
2. Open your new bot and press **Start** (send it any message).
3. Visit `https://api.telegram.org/bot<TOKEN>/getUpdates` in a browser and copy
   `"chat":{"id": ...}`. That number is your **chat ID**.

### 2. WhatsApp (optional, via CallMeBot)
Follow https://www.callmebot.com/blog/free-api-whatsapp-messages/ : add their number,
send the activation message, and you get an **API key**. Your phone number goes in international format, e.g. `+9715xxxxxxx`.

### 3. GitHub repository
1. Create a repo on github.com (public = unlimited free minutes; private = 2,000 min/month,
   which this uses roughly 40–70% of).
2. Upload all files from this folder, **including** `.github/workflows/monitor.yml`.
3. Go to Settings → Secrets and variables → Actions → **New repository secret** and add:
   - `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`
   - (optional) `CALLMEBOT_PHONE`, `CALLMEBOT_APIKEY`
4. Go to Actions → "IRONMAN registration monitor" → **Run workflow**. Within a minute you
   should get "✅ IRONMAN monitor is running" with the current status of each race.

## What you'll receive
- 🚨 **REGISTRATION OPEN** when a page's status turns OPEN
- ℹ️ any other status change, or a change in the registration text on the page
- ⚠️ a warning if a page fails for ~6 hours straight (URL changed or site blocking)
- 💓 a daily "still alive" summary (set `HEARTBEAT: "0"` in the workflow to turn it off)

## Adjusting
- Add or remove races, or fix URLs, in `races.json`.
- **Check the first status message.** If a race shows `UNKNOWN` or `HTTP_403/404`, open its URL,
  look at the registration wording, and correct the URL or the keywords in `PATTERNS`
  in `monitor.py`.
- Hradec Králové registration is run by Sport Evolution through **slotmarket.pl**, not the
  usual IRONMAN checkout. Once the 2027 event page appears there, put its direct URL in `races.json`.

## Limits
- GitHub may start hourly jobs a few minutes late.
- Some sites block cloud servers. If ironman.com returns 403 from GitHub, you'll get the ⚠️ alert.
- Registering and paying is up to you. The monitor only tells you when to do it.
