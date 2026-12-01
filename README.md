# Request Without Correspondence

A learning-project Telegram bot that guides a client through a short development brief and stores the confirmed request in SQLite. It can optionally notify a configured recipient in Telegram.

## How it works

- Offers four task types: website, Telegram bot, automation, and other.
- Collects the goal, desired actions and contact details, with optional examples, deadline and budget.
- Lets the user go back, skip optional questions, edit answers, restart or cancel.
- Saves the confirmed request before attempting delivery. If delivery fails, the user can retry; a network failure can result in a duplicate notification, but not a second database record.
- Accepts links as text; file uploads are not supported.

## Getting started

Python 3.10 or later, internet access and a Telegram bot token from [@BotFather](https://t.me/BotFather).

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
test -e .env || cp .env.example .env
```

On Windows use `.venv\Scripts\Activate.ps1` to activate the environment. If `.env` already exists, do not overwrite it. Set `BOT_TOKEN` in `.env`, then run:

```bash
python -m bot
```

Open your bot in a private Telegram chat and send `/start`. The bot runs only while this process is active. Stop it with Ctrl+C. Never commit or share the token or local database.

## Optional delivery

Start the bot and send `/myid` from the recipient's private chat with it. Stop the bot, set `RECIPIENT_CHAT_ID` in `.env`, and restart it. Then send a fictional test request. Without a recipient the request is stored locally, and the bot reports that it was not delivered.

`/cancel` cancels a form and `/resume` restores the current screen after a display failure. Only one instance should use a bot token at a time.

## Testing

```bash
python -m unittest discover -s tests -v
```

Tests use temporary databases and simulated delivery. They do not prove live Telegram delivery.

## Limitations

Unfinished forms and retry controls are held in memory and disappear after a restart. Confirmed requests are stored in the local database, with no administrator interface, automatic retention period or automatic retry queue. A confirmed delivery may be duplicated if the network fails before the response reaches the bot. This is a local learning project, not a production-ready service; review data protection, retention and access controls before handling real requests.

[Project screenshots and description in Telegram (Russian)](https://t.me/uwillrise/25)
