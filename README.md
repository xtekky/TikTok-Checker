<p align="center">
  <a href="https://tikultra.com/signup?utm_source=github&utm_medium=readme&utm_campaign=tiktok-checker&utm_content=hero&ref=gh-tiktok-checker-hero"><picture><source media="(prefers-color-scheme: dark)" srcset="assets/hero-dark.png"><img src="assets/hero-light.png" alt="TikTok Username Checker: Check if any @username is free, valid or taken. One at a time, or 25 per call. Get a free Tikultra API key." width="100%"></picture></a>
</p>

<p align="center">
  <a href="https://tikultra.com/signup?utm_source=github&utm_medium=readme&utm_campaign=tiktok-checker&utm_content=btn-free-key&ref=gh-tiktok-checker-btn-free-key"><picture><source media="(prefers-color-scheme: dark)" srcset="assets/btn-free-key-dark.png"><img src="assets/btn-free-key-light.png" alt="Get Free API Key" height="52"></picture></a>
  <a href="https://tikultra.com/signup?plan=hobby&utm_source=github&utm_medium=readme&utm_campaign=tiktok-checker&utm_content=btn-plan&ref=gh-tiktok-checker-btn-plan"><picture><source media="(prefers-color-scheme: dark)" srcset="assets/btn-plan-dark.png"><img src="assets/btn-plan-light.png" alt="Get 12,500 Requests ($19/mo)" height="52"></picture></a>
  <a href="https://tikultra.com/tools/tiktok-username-checker?utm_source=github&utm_medium=readme&utm_campaign=tiktok-checker&utm_content=btn-try"><picture><source media="(prefers-color-scheme: dark)" srcset="assets/btn-try-dark.png"><img src="assets/btn-try-light.png" alt="Try It Online" height="52"></picture></a>
</p>

# TikTok Rare Username Checker

Fast TikTok rare username checker from a wordlist (`usernames.txt`) or random 3L/4L generator.  
Checks real registration availability so **banned usernames are filtered out** (no fake web `404` hits), saves available handles live as they drop, and pings your **Telegram bot** or **Discord webhook** on every hit.

### Features
- **Filters banned handles** — separates `AVAILABLE`, `TAKEN` (including banned/reserved), and `INVALID`
- **Wordlist & rare-length filtering** — scan `usernames.txt` concurrently with `--min-len` / `--max-len` (e.g. only 3L/4L handles)
- **Built-in handle generator** — generate & check random 3L / 4L / 5L handles (`--gen 4 --charset letters`)
- **Telegram Bot & Discord alerts** — instant notifications on every available hit via `bin/config.json` or CLI flags
- **Live hit saving** — appends `.txt` hits to disk immediately (safe on `Ctrl+C`), plus `.csv` and `--json` export
- **Bulk status mode** — check active vs banned/missing profiles (followers, region, verified) 25 at a time
- **No proxies or cookies** — uses a free key from [tikultra.com](https://tikultra.com/signup?ref=ttchecker) under the hood

### Setup

```bash
pip install -r requirements.txt
cp .env.example .env
# add your free key from https://tikultra.com/signup?ref=ttchecker to .env
```

Optional — drop your Telegram bot token / chat ID or Discord webhook into [`bin/config.json`](bin/config.json) to get pinged automatically on hits:

```json
{
    "threads": 10,
    "retries": 3,
    "telegram": {
        "bot_token": "123456:ABC...",
        "chat_id": "987654321"
    },
    "webhook": {
        "enabled": true,
        "url": "https://discord.com/api/webhooks/..."
    }
}
```

### Usage

```bash
# check a wordlist and save available hits live
python checker.py -f bin/usernames.txt -t 3 -a -o available.txt

# filter a dictionary wordlist down to rare <=4 char handles
python checker.py -f wordlist.txt --max-len 4 -o rare.txt

# generate & check 25 random 4-letter handles
python checker.py --gen 4 -n 25 --charset letters -o hits.txt

# check specific handles + Telegram bot alert
python checker.py coolhandle rare4l --tg-token "$TG_TOKEN" --tg-chat "$TG_CHAT"

# bulk account status (active vs banned/missing + followers, region, verified)
python checker.py --status -f bin/usernames.txt -o status.csv
```

### Example Output

```text
  _____ _ _  _____     _     ___ _           _
 |_   _(_) ||_   _|__ | |__ / __| |_  ___ __| |_____ _ _
   | | | | / /| |/ _ \| / /| (__| ' \/ -_) _| / / -_) '_|
   |_| |_|_\_\|_|\___/|_\_\ \___|_||_\___\__|_\_\___|_|
  @xtekky · rare username checker · filters banned handles

22:34:02  +  AVAILABLE  @nova_studio               596ms
22:34:02  -  TAKEN      @tiktok                    742ms
22:34:02  !  INVALID    @a                         612ms  Include at least 2 characters in your username

  done in 0.9s · checked 3 · available 1 · taken 1 · invalid 1 · 3.3/s
  saved -> available.txt
```

### Community

Questions, wordlists, or script updates? Join the Telegram group: [t.me/onlpx](https://t.me/onlpx)

---

<sub>Legacy local web-signer scripts remain archived under <code>old/</code> and <code>signer/</code>.</sub>
