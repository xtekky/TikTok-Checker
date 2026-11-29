import argparse
import contextlib
import csv
import ctypes
import json
import os
import secrets
import string
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path
from typing import Any

import requests
from requests.adapters import HTTPAdapter

BASE_URL  = 'https://api.tikultra.com'
KEY_URL   = 'https://tikultra.com/signup?ref=ttchecker'
QUOTA_URL = 'https://tikultra.com/dash/billing?ref=ttchecker'

BANNER_LINES = (
    r'  _____ _ _  _____     _     ___ _           _',
    r' |_   _(_) ||_   _|__ | |__ / __| |_  ___ __| |_____ _ _',
    r"   | | | | / /| |/ _ \| / /| (__| ' \/ -_) _| / / -_) '_|",
    r'   |_| |_|_\_\|_|\___/|_\_\ \___|_||_\___\__|_\_\___|_|',
)

CHARSETS = {
    'letters': string.ascii_lowercase,
    'alnum':   string.ascii_lowercase + string.digits,
    'full':    string.ascii_lowercase + string.digits + '._',
}


class Palette:
    def __init__(self, enabled: bool) -> None:
        if enabled and os.name == 'nt':
            with contextlib.suppress(Exception):
                kernel32 = ctypes.windll.kernel32
                handle   = kernel32.GetStdHandle(-11)
                mode     = ctypes.c_ulong()
                kernel32.GetConsoleMode(handle, ctypes.byref(mode))
                kernel32.SetConsoleMode(handle, mode.value | 0x0004)
        self.on = enabled

    def _wrap(self, code: str, text: str) -> str:
        return f'\033[{code}m{text}\033[0m' if self.on else text

    def bold(self, text: str) -> str:
        return self._wrap('1', text)

    def dim(self, text: str) -> str:
        return self._wrap('2', text)

    def cyan(self, text: str) -> str:
        return self._wrap('96', text)

    def magenta(self, text: str) -> str:
        return self._wrap('95', text)

    def green(self, text: str) -> str:
        return self._wrap('92', text)

    def red(self, text: str) -> str:
        return self._wrap('91', text)

    def yellow(self, text: str) -> str:
        return self._wrap('93', text)


class CheckerError(RuntimeError):
    def __init__(self, status: int, code: str, message: str) -> None:
        self.status  = status
        self.code    = code
        self.message = message
        super().__init__(self._format())

    def _format(self) -> str:
        if self.status == 401:
            return f'invalid API key ({self.code}) — get one at {KEY_URL}'
        if self.status == 402:
            return f'quota limit reached — manage credits at {QUOTA_URL}'
        return f'[{self.status} {self.code}] {self.message}'


def load_config() -> dict[str, Any]:
    cfg_path = Path('bin/config.json')
    if not cfg_path.is_file():
        return {}
    try:
        data = json.loads(cfg_path.read_text(encoding='utf-8'))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def resolve_api_key(api_key: str | None = None) -> str:
    if api_key:
        return api_key.strip()

    env_key = os.environ.get('TIKULTRA_API_KEY', '').strip()
    if env_key:
        return env_key

    dotenv = Path('.env')
    if dotenv.is_file():
        for raw in dotenv.read_text(encoding='utf-8').splitlines():
            line = raw.strip()
            if not line or line.startswith('#') or '=' not in line:
                continue
            k, v = line.split('=', 1)
            if k.strip() == 'TIKULTRA_API_KEY':
                cleaned = v.strip().strip('\'"')
                if cleaned and cleaned != 'tku_your_api_key':
                    return cleaned

    raise RuntimeError(
        f'TIKULTRA_API_KEY is not set — add it to .env or your environment.\n'
        f'Free key: {KEY_URL}'
    )


def format_count(value: int | None) -> str:
    if value is None:
        return ''
    if value >= 1_000_000:
        return f'{value / 1_000_000:.1f}M'
    if value >= 1_000:
        return f'{value / 1_000:.1f}K'
    return str(value)


def set_terminal_title(text: str) -> None:
    if sys.stdout.isatty():
        sys.stdout.write(f'\033]0;{text}\007')
        sys.stdout.flush()


def print_banner(pal: Palette) -> None:
    colors = (pal.cyan, pal.cyan, pal.magenta, pal.magenta)
    print()
    for line, color in zip(BANNER_LINES, colors, strict=True):
        print(color(line))
    print(pal.dim('  @xtekky · rare username checker · filters banned handles'))
    print()


def generate_handles(
    length:  int,
    count:   int,
    charset: str = 'alnum',
    prefix:  str = '',
) -> list[str]:
    alphabet = CHARSETS[charset]
    out:  list[str] = []
    seen: set[str]  = set()
    attempts = 0
    max_attempts = max(count * 20, 200)

    while len(out) < count and attempts < max_attempts:
        attempts += 1
        body   = ''.join(secrets.choice(alphabet) for _ in range(length))
        handle = f'{prefix}{body}'.lower()
        if len(handle) < 2 or handle.isdigit() or handle.startswith('.') or handle.endswith('.') or '..' in handle:
            continue
        if handle not in seen:
            seen.add(handle)
            out.append(handle)
    return out


def collect_handles(
    handles:   list[str],
    file_path: str | None,
) -> list[str]:
    items = [h.strip().lstrip('@') for h in handles if h.strip()]
    if file_path:
        for line in Path(file_path).read_text(encoding='utf-8').splitlines():
            clean = line.strip().lstrip('@')
            if clean and not clean.startswith('#'):
                items.append(clean)
    return list(dict.fromkeys(items))


def send_webhook(
    url:        str,
    username:   str,
    latency_ms: int = 0,
) -> None:
    with contextlib.suppress(requests.RequestException):
        requests.post(
            url     = url,
            json    = {
                'embeds': [
                    {
                        'title':       f'@{username} is available',
                        'description': f'`{len(username)}` chars · checked in `{latency_ms}ms`',
                        'color':       0x22C55E,
                    }
                ]
            },
            timeout = 5.0,
        )


def send_telegram(
    bot_token:  str,
    chat_id:    str,
    username:   str,
    latency_ms: int = 0,
) -> None:
    text = f'Available TikTok username: <b>@{username}</b>\nLength: <code>{len(username)}</code> · {latency_ms}ms'
    with contextlib.suppress(requests.RequestException):
        requests.post(
            url     = f'https://api.telegram.org/bot{bot_token}/sendMessage',
            json    = {
                'chat_id':                  chat_id,
                'text':                     text,
                'parse_mode':               'HTML',
                'disable_web_page_preview': True,
            },
            timeout = 6.0,
        )


class TikTokChecker:
    def __init__(
        self,
        api_key:  str | None = None,
        base_url: str        = BASE_URL,
        timeout:  float      = 25.0,
        retries:  int        = 2,
        pool:     int        = 8,
    ) -> None:
        self.api_key  = resolve_api_key(api_key)
        self.base_url = base_url.rstrip('/')
        self.timeout  = timeout
        self.retries  = max(0, retries)
        self.pool     = max(2, pool)
        self._local   = threading.local()

    def _session(self) -> requests.Session:
        sess: requests.Session | None = getattr(self._local, 'session', None)
        if sess is None:
            sess    = requests.Session()
            adapter = HTTPAdapter(pool_connections=self.pool, pool_maxsize=self.pool)
            sess.mount('https://', adapter)
            sess.mount('http://', adapter)
            sess.headers.update(
                {
                    'X-API-Key': self.api_key,
                    'Accept':    'application/json',
                }
            )
            self._local.session = sess
        return sess

    def _post(
        self,
        path:    str,
        payload: dict[str, Any],
    ) -> tuple[dict[str, Any], int]:
        for attempt in range(self.retries + 1):
            t0   = time.perf_counter()
            resp = self._session().post(
                url     = f'{self.base_url}{path}',
                json    = payload,
                timeout = self.timeout,
            )
            ms   = round((time.perf_counter() - t0) * 1000)
            data = resp.json() if resp.content else {}

            if resp.status_code in (429, 502, 503, 504) and attempt < self.retries:
                time.sleep(0.6 * (2 ** attempt))
                continue

            if resp.status_code >= 400:
                err  = data.get('error', {}) if isinstance(data, dict) else {}
                code = str(err.get('code', f'http_{resp.status_code}'))
                msg  = str(err.get('message', resp.text.strip() or resp.reason))
                raise CheckerError(status=resp.status_code, code=code, message=msg)

            return data, ms

        raise CheckerError(status=503, code='retries_exhausted', message='request failed after retries')

    def check_username(self, username: str) -> dict[str, Any]:
        handle   = username.lstrip('@')
        data, ms = self._post('/v1/user/check-username', {'unique_id': handle})
        avail    = bool(data.get('is_available'))
        valid    = bool(data.get('is_valid', True))
        state    = 'available' if avail else ('taken' if valid else 'invalid')
        return {
            'username':     handle,
            'state':        state,
            'is_available': avail,
            'is_valid':     valid,
            'reason':       str(data.get('reason') or ''),
            'latency_ms':   ms,
        }

    def bulk_status(
        self,
        usernames: list[str],
        fast:      bool = False,
    ) -> list[dict[str, Any]]:
        cleaned = [u.strip().lstrip('@') for u in usernames if u.strip()]
        out: list[dict[str, Any]] = []
        for idx in range(0, len(cleaned), 25):
            data, ms = self._post(
                path    = '/v1/user/bulk-check',
                payload = {
                    'usernames': cleaned[idx : idx + 25],
                    'fast':      fast,
                },
            )
            for item in data.get('accounts', []):
                item['latency_ms'] = ms
                out.append(item)
        return out


def save_availability(
    out_path: Path,
    rows:     list[dict[str, Any]],
) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    if out_path.suffix == '.json':
        out_path.write_text(json.dumps(rows, indent=2), encoding='utf-8')
        return
    if out_path.suffix == '.csv':
        fields = ['username', 'state', 'is_available', 'is_valid', 'latency_ms', 'reason']
        with out_path.open('w', newline='', encoding='utf-8') as f:
            w = csv.DictWriter(f, fieldnames=fields, extrasaction='ignore')
            w.writeheader()
            w.writerows(rows)
        return
    hits = [r['username'] for r in rows if r['is_available']]
    out_path.write_text('\n'.join(hits) + ('\n' if hits else ''), encoding='utf-8')


def save_status(
    out_path: Path,
    accounts: list[dict[str, Any]],
) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    if out_path.suffix == '.json':
        out_path.write_text(json.dumps(accounts, indent=2), encoding='utf-8')
        return
    fields = ['target', 'active', 'banned_or_not_found', 'verified', 'private', 'follower_count', 'region']
    with out_path.open('w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction='ignore')
        w.writeheader()
        w.writerows(accounts)


def run_availability(
    client:         TikTokChecker,
    targets:        list[str],
    threads:        int,
    pal:            Palette,
    available_only: bool,
    json_mode:      bool,
    webhook_url:    str,
    tg_token:       str,
    tg_chat_id:     str,
    out_path:       Path | None,
) -> int:
    rows: list[dict[str, Any]] = []
    counts = {'available': 0, 'taken': 0, 'invalid': 0, 'errors': 0}
    lock   = threading.Lock()
    stop   = threading.Event()
    fatal: list[str] = []
    t_start = time.perf_counter()
    stream_txt = out_path if (out_path and out_path.suffix not in ('.json', '.csv')) else None
    if stream_txt:
        stream_txt.parent.mkdir(parents=True, exist_ok=True)

    def worker(handle: str) -> None:
        if stop.is_set():
            return
        try:
            row = client.check_username(handle)
        except CheckerError as exc:
            if exc.status in (401, 402):
                with lock:
                    if not fatal:
                        fatal.append(str(exc))
                stop.set()
                return
            with lock:
                counts['errors'] += 1
                if not json_mode:
                    ts = datetime.now().strftime('%H:%M:%S')
                    print(f'{pal.dim(ts)}  {pal.yellow("!")}  {pal.yellow("ERROR    ")}  @{handle:<25} {pal.dim(str(exc))}')
            return
        except requests.RequestException as exc:
            with lock:
                counts['errors'] += 1
                if not json_mode:
                    ts = datetime.now().strftime('%H:%M:%S')
                    print(f'{pal.dim(ts)}  {pal.yellow("!")}  {pal.yellow("ERROR    ")}  @{handle:<25} {pal.dim(str(exc))}')
            return

        with lock:
            rows.append(row)
            counts[row['state']] += 1
            if row['is_available'] and stream_txt:
                with stream_txt.open('a', encoding='utf-8') as f:
                    f.write(f'{handle}\n')
            done = len(rows) + counts['errors']
            rate = done / max(time.perf_counter() - t_start, 0.001)
            set_terminal_title(
                f'TikTok Checker | {done}/{len(targets)} | avail: {counts["available"]} | {rate:.1f}/s'
            )

            if not json_mode and (not available_only or row['is_available']):
                ts = datetime.now().strftime('%H:%M:%S')
                ms = pal.dim(f'{row["latency_ms"]}ms')
                if row['state'] == 'available':
                    badge = f'{pal.green("+")}  {pal.bold(pal.green("AVAILABLE"))}'
                    name  = pal.bold(f'@{handle:<25}')
                    extra = ''
                elif row['state'] == 'taken':
                    badge = f'{pal.red("-")}  {pal.dim("TAKEN    ")}'
                    name  = pal.dim(f'@{handle:<25}')
                    extra = ''
                else:
                    badge = f'{pal.yellow("!")}  {pal.yellow("INVALID  ")}'
                    name  = f'@{handle:<25}'
                    extra = f'  {pal.dim(row["reason"][:50])}' if row['reason'] else ''
                print(f'{pal.dim(ts)}  {badge}  {name} {ms}{extra}')

        if row['is_available']:
            if webhook_url:
                send_webhook(webhook_url, handle, row['latency_ms'])
            if tg_token and tg_chat_id:
                send_telegram(tg_token, tg_chat_id, handle, row['latency_ms'])

    try:
        with ThreadPoolExecutor(max_workers=max(1, threads)) as pool:
            futs = [pool.submit(worker, h) for h in targets]
            for fut in as_completed(futs):
                fut.result()
    except KeyboardInterrupt:
        stop.set()
        if not json_mode:
            print(pal.dim('\ninterrupted — wrapping up...'))

    if fatal:
        print(f'error: {fatal[0]}', file=sys.stderr)
        return 1

    if out_path and not stream_txt:
        save_availability(out_path, rows)

    if json_mode:
        print(json.dumps(rows, indent=2))
        return 0

    elapsed = max(time.perf_counter() - t_start, 0.001)
    rate    = len(rows) / elapsed
    avail_n = counts['available']
    print()
    summary = (
        f'done in {elapsed:.1f}s · checked {len(rows)} · '
        f'{pal.green(f"available {avail_n}")} · '
        f'taken {counts["taken"]} · invalid {counts["invalid"]} · {rate:.1f}/s'
    )
    print(f'  {summary}')
    if out_path:
        print(pal.dim(f'  saved -> {out_path}'))
    print()
    return 0


def run_status(
    client:    TikTokChecker,
    targets:   list[str],
    fast:      bool,
    pal:       Palette,
    json_mode: bool,
    out_path:  Path | None,
) -> int:
    t_start  = time.perf_counter()
    accounts = client.bulk_status(targets, fast=fast)

    if out_path:
        save_status(out_path, accounts)

    if json_mode:
        print(json.dumps(accounts, indent=2))
        return 0

    active_n = 0
    for item in accounts:
        ts     = datetime.now().strftime('%H:%M:%S')
        handle = str(item.get('target') or item.get('unique_id') or '')
        active = bool(item.get('active'))
        if active:
            active_n += 1
            badge  = f'{pal.green("+")}  {pal.bold(pal.green("ACTIVE   "))}'
            parts  = []
            fol    = format_count(item.get('follower_count'))
            if fol:
                parts.append(f'{fol} followers')
            if item.get('region'):
                parts.append(str(item['region']))
            if item.get('verified'):
                parts.append(pal.cyan('verified'))
            if item.get('private'):
                parts.append(pal.yellow('private'))
            detail = '  '.join(parts)
            print(f'{pal.dim(ts)}  {badge}  @{handle:<25} {detail}')
        else:
            badge = f'{pal.red("-")}  {pal.dim("NOT FOUND")}'
            print(f'{pal.dim(ts)}  {badge}  {pal.dim(f"@{handle}")}')

    elapsed = max(time.perf_counter() - t_start, 0.001)
    print()
    print(
        f'  done in {elapsed:.1f}s · checked {len(accounts)} · '
        f'{pal.green(f"active {active_n}")} · missing/banned {len(accounts) - active_n}'
    )
    if out_path:
        print(pal.dim(f'  saved -> {out_path}'))
    print()
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog            = 'checker.py',
        description     = 'TikTok rare username availability & account status checker.',
        formatter_class = argparse.RawTextHelpFormatter,
    )
    parser.add_argument('usernames', nargs='*', help='usernames to check')
    parser.add_argument('-f', '--file',           help='path to wordlist (one username per line)')
    parser.add_argument('--min-len',              type=int, help='skip handles shorter than N chars')
    parser.add_argument('--max-len',              type=int, help='skip handles longer than N chars (e.g. 4 for rare 3L/4L)')
    parser.add_argument('-g', '--gen',            type=int, help='generate random handles of length N (e.g. 4)')
    parser.add_argument('-n', '--count',          type=int, default=20, help='number of generated handles (default: 20)')
    parser.add_argument('--charset',              choices=tuple(CHARSETS), default='alnum', help='generator charset')
    parser.add_argument('--prefix',               default='', help='optional prefix for generated handles')
    parser.add_argument('-t', '--threads',        type=int, default=3, help='concurrent workers (default: 3)')
    parser.add_argument('--retries',              type=int, help='retries on rate-limit / transient errors')
    parser.add_argument('--status',               action='store_true', help='bulk active/banned/profile status check (25/call)')
    parser.add_argument('--fast',                 action='store_true', help='existence-only mode for --status')
    parser.add_argument('-a', '--available-only', action='store_true', help='only print available handles')
    parser.add_argument('-o', '--out',            help='save hits (.txt appends live, or .csv / .json)')
    parser.add_argument('--webhook',              help='Discord webhook URL for available hits')
    parser.add_argument('--tg-token',             help='Telegram bot token for hit alerts (or bin/config.json)')
    parser.add_argument('--tg-chat',              help='Telegram chat ID for hit alerts (or bin/config.json)')
    parser.add_argument('--api-key',              help='API key (or set TIKULTRA_API_KEY / .env)')
    parser.add_argument('--json',                 action='store_true', help='output raw JSON')
    parser.add_argument('--no-color',             action='store_true', help='disable ANSI colors')
    return parser


def main() -> int:
    parser = build_parser()
    args   = parser.parse_args()
    cfg    = load_config()
    pal    = Palette(enabled=sys.stdout.isatty() and not args.no_color and not args.json and not os.environ.get('NO_COLOR'))

    targets = collect_handles(args.usernames, args.file)
    if args.gen:
        targets.extend(
            generate_handles(
                length  = args.gen,
                count   = args.count,
                charset = args.charset,
                prefix  = args.prefix,
            )
        )
        targets = list(dict.fromkeys(targets))

    if args.min_len is not None:
        targets = [h for h in targets if len(h) >= args.min_len]
    if args.max_len is not None:
        targets = [h for h in targets if len(h) <= args.max_len]

    if not args.json:
        print_banner(pal)

    if not targets:
        print('  usage:')
        print('    python checker.py -f bin/usernames.txt -t 3 -a -o available.txt')
        print('    python checker.py -f wordlist.txt --max-len 4 -o rare.txt')
        print('    python checker.py --gen 4 -n 25 --charset letters')
        print('    python checker.py tiktok zachking myhandle')
        print('    python checker.py --status -f bin/usernames.txt -o status.csv')
        print()
        return 0

    retries = args.retries if args.retries is not None else int(cfg.get('retries', 2))
    wh_cfg  = cfg.get('webhook') if isinstance(cfg.get('webhook'), dict) else {}
    tg_cfg  = cfg.get('telegram') if isinstance(cfg.get('telegram'), dict) else {}
    webhook = args.webhook or (str(wh_cfg.get('url') or '').strip() if wh_cfg.get('enabled') else '')
    tg_tok  = args.tg_token or os.environ.get('TELEGRAM_BOT_TOKEN', '').strip() or str(tg_cfg.get('bot_token') or '').strip()
    tg_chat = args.tg_chat or os.environ.get('TELEGRAM_CHAT_ID', '').strip() or str(tg_cfg.get('chat_id') or '').strip()
    out     = Path(args.out) if args.out else None

    try:
        client = TikTokChecker(
            api_key = args.api_key,
            retries = retries,
            pool    = max(args.threads, 4),
        )
        if args.status:
            return run_status(
                client    = client,
                targets   = targets,
                fast      = args.fast,
                pal       = pal,
                json_mode = args.json,
                out_path  = out,
            )
        return run_availability(
            client         = client,
            targets        = targets,
            threads        = args.threads,
            pal            = pal,
            available_only = args.available_only,
            json_mode      = args.json,
            webhook_url    = webhook,
            tg_token       = tg_tok,
            tg_chat_id     = tg_chat,
            out_path       = out,
        )
    except (RuntimeError, requests.RequestException) as exc:
        print(f'error: {exc}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
