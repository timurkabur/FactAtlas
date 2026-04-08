import hashlib
import json
import os
import random
import re
import threading
import time
import urllib.parse
import urllib.request
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from facts_data import FACTS
from flags_data import get_country_flag


API_URL = "https://api.telegram.org/bot{token}/{method}"
USED_FACTS_FILE = Path("used_facts.json")
DEBUG_LOG_FILE = Path("debug.log")


COUNTRY_ALIASES = {
    "оаэ": "ОАЭ",
    "юар": "ЮАР",
    "сша": "США",
    "южная корея": "Южная Корея",
    "корея": "Южная Корея",
    "новая зеландия": "Новая Зеландия",
    "шри ланка": "Шри-Ланка",
    "британия": "Великобритания",
    "англия": "Великобритания",
}


def load_json(path: Path, default):
    if not path.exists():
        return default

    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return default


def save_json(path: Path, data):
    path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def log_debug(message: str):
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    with DEBUG_LOG_FILE.open("a", encoding="utf-8") as handle:
        handle.write(f"[{timestamp}] {message}\n")


def api_call(token: str, method: str, params=None):
    params = params or {}
    encoded_params = urllib.parse.urlencode(params).encode("utf-8")
    url = API_URL.format(token=token, method=method)

    request = urllib.request.Request(
        url,
        data=encoded_params,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        return json.loads(response.read().decode("utf-8"))


def normalize_country_name(value: str) -> str:
    return " ".join(value.lower().replace("ё", "е").split())


def normalize_command_token(token: str) -> str:
    return token.split("@", 1)[0].lower()


def build_country_index():
    index = {}
    for country in FACTS:
        index[normalize_country_name(country)] = country

    for alias, country in COUNTRY_ALIASES.items():
        index[normalize_country_name(alias)] = country

    return index


COUNTRY_INDEX = build_country_index()


def format_country_name(country: str) -> str:
    return f"{get_country_flag(country)} {country}"


def build_bot_usernames(token: str):
    usernames = set()
    configured = os.getenv("TELEGRAM_BOT_USERNAME")
    if configured:
        usernames.add(configured.lower().lstrip("@"))

    try:
        response = api_call(token, "getMe")
        username = response.get("result", {}).get("username")
        if username:
            usernames.add(username.lower())
    except Exception as error:
        log_debug(f"getMe failed: {error}")

    return usernames


def parse_country_argument(text: str):
    parts = text.strip().split(maxsplit=1)
    if len(parts) < 2:
        return None

    candidate = normalize_country_name(parts[1])
    return COUNTRY_INDEX.get(candidate)


def parse_mentioned_country(text: str, bot_usernames: set[str]):
    lowered = text.lower()
    for username in bot_usernames:
        mention = f"@{username}"
        if mention not in lowered:
            continue

        cleaned = re.sub(rf"@{re.escape(username)}", " ", lowered, flags=re.IGNORECASE)
        cleaned = cleaned.replace("факт", " ")
        cleaned = cleaned.replace("fact", " ")
        candidate = normalize_country_name(cleaned)
        if not candidate:
            return None
        return COUNTRY_INDEX.get(candidate)

    return None


def get_unused_fact(country: str, used_facts: dict):
    facts = FACTS[country]
    used = set(used_facts.get(country, []))
    available_indexes = [index for index in range(len(facts)) if index not in used]

    if not available_indexes:
        return None

    selected_index = random.choice(available_indexes)
    used_facts.setdefault(country, []).append(selected_index)
    return facts[selected_index]


def get_random_country_with_facts(used_facts: dict):
    countries = list(FACTS.keys())
    random.shuffle(countries)

    for country in countries:
        used = set(used_facts.get(country, []))
        if len(used) < len(FACTS[country]):
            return country

    return None


def build_help_message():
    return (
        "Я присылаю интересные факты о странах на русском.\n\n"
        "Команды:\n"
        "/start - краткая инструкция\n"
        "/fact - случайная страна и новый факт\n"
        "/fact страна - факт о конкретной стране\n"
        "/countries - список стран\n\n"
        "В группе можно вызывать меня так:\n"
        "@FactAtlas_bot Япония\n"
        "/fact@FactAtlas_bot Исландия"
    )


def build_fact_message(country: str, fact: str):
    return f"Страна: {format_country_name(country)}\n\nИнтересный факт:\n{fact}"


def send_message(token: str, chat_id: int, text: str):
    api_call(
        token,
        "sendMessage",
        {
            "chat_id": chat_id,
            "text": text,
        },
    )


def answer_inline_query(token: str, inline_query_id: str, results: list[dict]):
    api_call(
        token,
        "answerInlineQuery",
        {
            "inline_query_id": inline_query_id,
            "results": json.dumps(results, ensure_ascii=False),
            "cache_time": 0,
            "is_personal": True,
        },
    )


class FactStore:
    def __init__(self, path: Path):
        self.path = path
        self.lock = threading.Lock()
        self.used_facts = load_json(path, {})

    def save(self):
        save_json(self.path, self.used_facts)

    def send_random_or_country_fact(self, token: str, chat_id: int, country: str | None):
        with self.lock:
            if country is None:
                country = get_random_country_with_facts(self.used_facts)
                if country is None:
                    send_message(
                        token,
                        chat_id,
                        "Я уже выдал все сохраненные факты. Добавь новые факты в базу, и я продолжу.",
                    )
                    return False

            fact = get_unused_fact(country, self.used_facts)
            if fact is None:
                send_message(
                    token,
                    chat_id,
                    f"По стране {format_country_name(country)} факты закончились. Добавь новые, чтобы я мог продолжить.",
                )
                return False

            self.save()

        send_message(token, chat_id, build_fact_message(country, fact))
        return True

    def build_inline_results(self, query_text: str):
        with self.lock:
            query_text = query_text.strip()
            country = COUNTRY_INDEX.get(normalize_country_name(query_text)) if query_text else None
            if country is None:
                country = get_random_country_with_facts(self.used_facts)
                if country is None:
                    return [
                        {
                            "type": "article",
                            "id": str(uuid.uuid4()),
                            "title": "Факты временно закончились",
                            "description": "Добавь новые факты в базу бота",
                            "input_message_content": {
                                "message_text": "Факты временно закончились. Добавь новые в базу бота."
                            },
                        }
                    ]

            fact = get_unused_fact(country, self.used_facts)
            if fact is None:
                self.used_facts[country] = []
                fact = get_unused_fact(country, self.used_facts)

            if fact is not None:
                self.save()

        if fact is None:
            return [
                {
                    "type": "article",
                    "id": str(uuid.uuid4()),
                    "title": "Факты временно закончились",
                    "description": "Добавь новые факты в базу бота",
                    "input_message_content": {
                        "message_text": "Факты временно закончились. Добавь новые в базу бота."
                    },
                }
            ]

        title = format_country_name(country)
        return [
            {
                "type": "article",
                "id": str(uuid.uuid4()),
                "title": f"Интересный факт: {title}",
                "description": "Факт появится после отправки в чат",
                "input_message_content": {
                    "message_text": build_fact_message(country, fact),
                },
            }
        ]


def set_webhook(token: str, webhook_url: str, secret_token: str | None = None):
    params = {
        "url": webhook_url,
        "allowed_updates": json.dumps(["message", "inline_query"]),
        "drop_pending_updates": "true",
    }
    if secret_token:
        params["secret_token"] = secret_token

    response = api_call(token, "setWebhook", params)
    log_debug(f"setWebhook response={response}")
    return response


def delete_webhook(token: str):
    response = api_call(token, "deleteWebhook", {"drop_pending_updates": "true"})
    log_debug(f"deleteWebhook response={response}")
    return response


def handle_message(token: str, message: dict, fact_store: FactStore, bot_usernames: set[str]):
    chat_id = message["chat"]["id"]
    text = message.get("text", "").strip()
    chat_type = message.get("chat", {}).get("type", "unknown")
    log_debug(f"message chat_type={chat_type} chat_id={chat_id} text={text!r}")

    if not text:
        return

    parts = text.split(maxsplit=1)
    command_token = normalize_command_token(parts[0])

    if command_token == "/start":
        send_message(token, chat_id, build_help_message())
        return

    if command_token == "/countries":
        countries = "\n".join(
            f"- {format_country_name(country)}" for country in sorted(FACTS.keys())
        )
        send_message(token, chat_id, f"Доступные страны:\n{countries}")
        return

    if command_token == "/fact":
        country = parse_country_argument(text)
        if country is None and len(parts) > 1:
            send_message(
                token,
                chat_id,
                "Не смог распознать страну. Используй /countries, чтобы посмотреть доступные варианты.",
            )
            return

        fact_store.send_random_or_country_fact(token, chat_id, country)
        return

    if bot_usernames and any(f"@{username}" in text.lower() for username in bot_usernames):
        country = parse_mentioned_country(text, bot_usernames)
        fact_store.send_random_or_country_fact(token, chat_id, country)


def handle_inline_query(token: str, inline_query: dict, fact_store: FactStore):
    query = inline_query.get("query", "")
    log_debug(f"inline_query id={inline_query.get('id')} query={query!r}")
    results = fact_store.build_inline_results(query)
    answer_inline_query(token, inline_query["id"], results)


class TelegramWebhookHandler(BaseHTTPRequestHandler):
    token = ""
    bot_usernames: set[str] = set()
    fact_store: FactStore | None = None
    webhook_path = "/"
    webhook_secret_token: str | None = None

    def _send_json(self, status: int, payload: dict):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/healthz":
            self._send_json(200, {"ok": True})
            return

        self._send_json(404, {"ok": False})

    def do_POST(self):
        if self.path != self.webhook_path:
            self._send_json(404, {"ok": False})
            return

        if self.webhook_secret_token:
            header_token = self.headers.get("X-Telegram-Bot-Api-Secret-Token")
            if header_token != self.webhook_secret_token:
                log_debug("webhook rejected: invalid secret token")
                self._send_json(403, {"ok": False})
                return

        length = int(self.headers.get("Content-Length", "0"))
        raw_body = self.rfile.read(length)

        try:
            update = json.loads(raw_body.decode("utf-8"))
        except json.JSONDecodeError:
            self._send_json(400, {"ok": False})
            return

        update_keys = ",".join(sorted(k for k in update.keys() if k != "update_id"))
        log_debug(f"webhook update_id={update.get('update_id')} keys={update_keys}")

        try:
            if "message" in update:
                handle_message(
                    self.token,
                    update["message"],
                    self.fact_store,
                    self.bot_usernames,
                )
            elif "inline_query" in update:
                handle_inline_query(self.token, update["inline_query"], self.fact_store)
            elif "edited_message" in update:
                log_debug(f"edited_message text={update['edited_message'].get('text', '')!r}")
            elif "channel_post" in update:
                log_debug(f"channel_post text={update['channel_post'].get('text', '')!r}")
            elif "my_chat_member" in update:
                chat = update["my_chat_member"].get("chat", {})
                log_debug(f"my_chat_member chat_id={chat.get('id')} title={chat.get('title', '')!r}")
        except Exception as error:
            log_debug(f"handler error: {error}")
            self._send_json(500, {"ok": False})
            return

        self._send_json(200, {"ok": True})

    def log_message(self, format, *args):
        return


def build_webhook_config(token: str):
    port = int(os.getenv("PORT", "10000"))
    host = os.getenv("HOST", "0.0.0.0")
    base_url = os.getenv("WEBHOOK_BASE_URL") or os.getenv("RENDER_EXTERNAL_URL")
    secret = os.getenv("WEBHOOK_SECRET_TOKEN")
    if not secret:
        secret = hashlib.sha256(token.encode("utf-8")).hexdigest()[:32]

    path_secret = os.getenv("WEBHOOK_PATH_SECRET")
    if not path_secret:
        path_secret = hashlib.sha256(f"path:{token}".encode("utf-8")).hexdigest()[:24]

    webhook_path = f"/telegram/{path_secret}"
    webhook_url = f"{base_url.rstrip('/')}{webhook_path}" if base_url else None

    return {
        "host": host,
        "port": port,
        "webhook_path": webhook_path,
        "webhook_url": webhook_url,
        "secret_token": secret,
    }


def main():
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    if not token:
        raise RuntimeError("Не задана переменная окружения TELEGRAM_BOT_TOKEN")

    fact_store = FactStore(USED_FACTS_FILE)
    bot_usernames = build_bot_usernames(token)
    webhook = build_webhook_config(token)

    if webhook["webhook_url"]:
        set_webhook(token, webhook["webhook_url"], webhook["secret_token"])
    else:
        log_debug("WEBHOOK_BASE_URL/RENDER_EXTERNAL_URL is not set; webhook was not registered")

    TelegramWebhookHandler.token = token
    TelegramWebhookHandler.bot_usernames = bot_usernames
    TelegramWebhookHandler.fact_store = fact_store
    TelegramWebhookHandler.webhook_path = webhook["webhook_path"]
    TelegramWebhookHandler.webhook_secret_token = webhook["secret_token"]

    server = ThreadingHTTPServer((webhook["host"], webhook["port"]), TelegramWebhookHandler)
    log_debug(
        f"server started host={webhook['host']} port={webhook['port']} path={webhook['webhook_path']}"
    )
    server.serve_forever()


if __name__ == "__main__":
    main()
