#!/usr/bin/env python3
"""Prism Preflight — локальный чекер и статический сервер прототипа.

Запуск:
    python3 server.py
    открыть http://127.0.0.1:8093

Проверка без интерфейса:
    python3 server.py --check https://example.ru
"""

from __future__ import annotations

import argparse
import json
import os
import re
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from html.parser import HTMLParser
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

SITE_DIR = Path(__file__).resolve().parent
USER_AGENT = "PrismPreflight/0.2 (+prototype; public pages only)"
MAX_LINKS = 8
TIMEOUT = 15


class PageParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.title = ""
        self.description = ""
        self.h1 = 0
        self.images = 0
        self.images_without_alt = 0
        self.forms = 0
        self.inputs = 0
        self.labels = 0
        self.links: list[str] = []
        self._in_title = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = {key.lower(): (value or "") for key, value in attrs}
        tag = tag.lower()

        if tag == "title":
            self._in_title = True
        elif tag == "meta":
            name = attributes.get("name", "").lower()
            if name == "description":
                self.description = attributes.get("content", "").strip()
        elif tag == "h1":
            self.h1 += 1
        elif tag == "img":
            self.images += 1
            if "alt" not in attributes or not attributes["alt"].strip():
                self.images_without_alt += 1
        elif tag == "form":
            self.forms += 1
        elif tag in {"input", "textarea", "select"}:
            self.inputs += 1
        elif tag == "label":
            self.labels += 1
        elif tag == "a":
            href = attributes.get("href", "").strip()
            if href:
                self.links.append(href)

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "title":
            self._in_title = False

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self.title += data


def normalize_url(raw: str) -> str:
    value = (raw or "").strip()
    if not value:
        raise ValueError("Пустой адрес")
    if not re.match(r"^[a-z][a-z0-9+.-]*://", value, re.I):
        value = "https://" + value
    parsed = urllib.parse.urlparse(value)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("Нужен адрес вида https://example.ru")
    return urllib.parse.urlunparse(parsed._replace(fragment=""))


def is_private_host(hostname: str) -> bool:
    host = (hostname or "").lower()
    if host in {"localhost", "127.0.0.1", "::1"}:
        return True
    if host.endswith(".local"):
        return True
    if host.startswith("10.") or host.startswith("192.168.") or host.startswith("169.254."):
        return True
    if host.startswith("172."):
        try:
            second = int(host.split(".")[1])
            if 16 <= second <= 31:
                return True
        except (IndexError, ValueError):
            pass
    return False


def fetch(url: str, method: str = "GET", timeout: int = TIMEOUT) -> tuple[int, bytes, dict[str, str]]:
    request = urllib.request.Request(
        url,
        method=method,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Encoding": "identity",
        },
    )
    context = ssl.create_default_context()
    try:
        with urllib.request.urlopen(request, timeout=timeout, context=context) as response:
            return response.status, response.read(2_000_000), dict(response.headers)
    except urllib.error.HTTPError as error:
        return error.code, error.read(500_000), dict(error.headers)


def decode_html(body: bytes, headers: dict[str, str]) -> str:
    content_type = headers.get("Content-Type", "")
    charset = "utf-8"
    match = re.search(r"charset=([\w-]+)", content_type, re.I)
    if match:
        charset = match.group(1)
    try:
        return body.decode(charset, errors="replace")
    except LookupError:
        return body.decode("utf-8", errors="replace")


def same_origin(base_url: str, candidate: str) -> bool:
    try:
        base = urllib.parse.urlparse(base_url)
        target = urllib.parse.urlparse(urllib.parse.urljoin(base_url, candidate))
        return target.scheme in {"http", "https"} and target.netloc == base.netloc
    except Exception:
        return False


def check_target_url(base_url: str, href: str) -> tuple[str, int | None]:
    full_url = urllib.parse.urljoin(base_url, href)
    if not same_origin(base_url, full_url):
        return full_url, None
    try:
        status, _, _ = fetch(full_url, method="HEAD", timeout=8)
        if status in {405, 501}:
            status, _, _ = fetch(full_url, method="GET", timeout=8)
        return full_url, status
    except Exception:
        return full_url, None


def check_url(raw_url: str, allow_private: bool = False) -> dict:
    started = time.perf_counter()
    url = normalize_url(raw_url)
    host = urllib.parse.urlparse(url).hostname or ""
    if is_private_host(host) and not allow_private:
        raise ValueError("Локальные адреса отключены. Запустите с --allow-private для проверки своего сайта.")

    findings: list[dict] = []
    status = None
    headers: dict[str, str] = {}
    html = ""
    fetch_error = ""

    try:
        status, body, headers = fetch(url)
        html = decode_html(body, headers)
    except Exception as error:
        fetch_error = str(error)

    parsed = PageParser()
    if html:
        try:
            parsed.feed(html)
        except Exception:
            pass

    if fetch_error:
        findings.append({
            "severity": "critical",
            "category": "Доступность",
            "title": "Сайт не ответил",
            "detail": f"Не удалось получить страницу: {fetch_error}",
            "page": url,
            "fix": "Проверить адрес, DNS, SSL и доступность сервера.",
        })
    elif status and status >= 400:
        findings.append({
            "severity": "critical",
            "category": "Доступность",
            "title": f"Страница отвечает {status}",
            "detail": "Публичная страница возвращает ошибку. Клиент увидит её вместо сайта.",
            "page": url,
            "fix": "Проверить маршрут, редирект или содержимое страницы.",
        })

    if urllib.parse.urlparse(url).scheme != "https":
        findings.append({
            "severity": "critical",
            "category": "Безопасность",
            "title": "Нет HTTPS",
            "detail": "Сайт открывается по HTTP. Браузеры помечают такие страницы как небезопасные.",
            "page": url,
            "fix": "Подключить HTTPS и перенаправить HTTP на HTTPS.",
        })

    title = parsed.title.strip()
    if not title:
        findings.append({
            "severity": "critical",
            "category": "SEO",
            "title": "Нет заголовка страницы",
            "detail": "В <title> пусто. Поиск и вкладка браузера не понимают, о чём страница.",
            "page": url,
            "fix": "Добавить уникальный title до 65 символов.",
        })
    elif len(title) > 70:
        findings.append({
            "severity": "warning",
            "category": "SEO",
            "title": "Слишком длинный title",
            "detail": f"Заголовок — {len(title)} символов, в выдаче он обрежется.",
            "page": url,
            "fix": "Сократить до 55–65 символов и оставить главный запрос.",
        })

    if not parsed.description:
        findings.append({
            "severity": "warning",
            "category": "SEO",
            "title": "Нет meta description",
            "detail": "Поисковые системы не получают описание страницы.",
            "page": url,
            "fix": "Добавить описание на 120–160 символов.",
        })

    if parsed.h1 == 0:
        findings.append({
            "severity": "warning",
            "category": "Структура",
            "title": "Нет H1",
            "detail": "На странице не найден главный заголовок.",
            "page": url,
            "fix": "Добавить один H1, отражающий тему страницы.",
        })
    elif parsed.h1 > 1:
        findings.append({
            "severity": "warning",
            "category": "Структура",
            "title": f"{parsed.h1} заголовка H1",
            "detail": "Несколько главных заголовков путают структуру документа.",
            "page": url,
            "fix": "Оставить один H1, остальные понизить до H2.",
        })

    if parsed.images_without_alt:
        findings.append({
            "severity": "warning",
            "category": "Доступность",
            "title": f"Нет описания у {parsed.images_without_alt} изображений",
            "detail": "Изображения без alt мешают скринридерам и снижают оценку доступности.",
            "page": url,
            "fix": "Добавить описание или alt=\"\" для декоративных картинок.",
        })

    if parsed.forms and parsed.inputs and parsed.labels < parsed.inputs:
        findings.append({
            "severity": "warning",
            "category": "Формы",
            "title": "У полей формы мало подписей",
            "detail": f"Полей: {parsed.inputs}, подписей: {parsed.labels}. Пользователю сложнее заполнять форму.",
            "page": url,
            "fix": "Добавить label или aria-label к каждому полю.",
        })

    broken: list[str] = []
    checked_links = 0
    seen: set[str] = set()
    for href in parsed.links:
        if href.startswith(("#", "mailto:", "tel:", "javascript:")):
            continue
        if not same_origin(url, href):
            continue
        full_url = urllib.parse.urljoin(url, href)
        if full_url in seen:
            continue
        seen.add(full_url)
        checked_links += 1
        if checked_links > MAX_LINKS:
            break
        _, link_status = check_target_url(url, href)
        if link_status is not None and link_status >= 400:
            broken.append(f"{urllib.parse.urlparse(full_url).path or '/'} ({link_status})")

    if broken:
        findings.append({
            "severity": "critical",
            "category": "Ссылки",
            "title": f"{len(broken)} битых ссылок",
            "detail": "Проверка публичных ссылок вернула ошибки: " + ", ".join(broken[:4]),
            "page": url,
            "fix": "Обновить адреса или убрать ссылки до сдачи.",
        })

    for path, label in (("/robots.txt", "robots.txt"), ("/sitemap.xml", "sitemap.xml")):
        target = urllib.parse.urljoin(url, path)
        try:
            code, _, _ = fetch(target, method="GET", timeout=8)
            exists = 200 <= code < 400
        except Exception:
            exists = False
        if not exists:
            findings.append({
                "severity": "warning",
                "category": "Индексация",
                "title": f"Нет {label}",
                "detail": f"{path} не отвечает. Поисковые системы будут медленнее находить страницы.",
                "page": target,
                "fix": "Создать файл и добавить ссылку в robots.txt.",
            })

    elapsed_ms = (time.perf_counter() - started) * 1000
    if elapsed_ms > 1500:
        findings.append({
            "severity": "warning",
            "category": "Скорость",
            "title": "Медленный первый ответ",
            "detail": f"Сервер отвечает {elapsed_ms / 1000:.1f} секунды.",
            "page": url,
            "fix": "Проверить хостинг, кэш и размер первого ответа.",
        })

    critical = sum(1 for item in findings if item["severity"] == "critical")
    warning = sum(1 for item in findings if item["severity"] == "warning")
    score = max(0, min(100, 100 - critical * 12 - warning * 4))
    duration = f"{elapsed_ms / 1000:.1f}".replace(".", ",") + " с"

    return {
        "url": url,
        "agency": "Ваша студия",
        "score": score,
        "pages": 1,
        "duration": duration,
        "generatedAt": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "demo": False,
        "findings": findings,
        "meta": {
            "status": status,
            "title": title,
            "links_checked": min(checked_links, MAX_LINKS),
            "images": parsed.images,
            "forms": parsed.forms,
        },
    }


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(SITE_DIR), **kwargs)

    def end_headers(self) -> None:
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, OPTIONS")
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def do_OPTIONS(self) -> None:
        self.send_response(204)
        self.end_headers()

    def do_GET(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path == "/health":
            self._json({"status": "ok", "service": "prism-preflight", "version": "0.2"})
            return
        if parsed.path == "/check":
            params = urllib.parse.parse_qs(parsed.query)
            raw_url = (params.get("url") or [""])[0]
            try:
                result = check_url(raw_url, allow_private=os.environ.get("ALLOW_PRIVATE") == "1")
                self._json(result)
            except ValueError as error:
                self._json({"error": str(error)}, status=400)
            except Exception as error:
                self._json({"error": f"Ошибка проверки: {error}"}, status=500)
            return
        super().do_GET()

    def _json(self, payload: dict, status: int = 200) -> None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, fmt: str, *args) -> None:
        sys.stderr.write("[preflight] " + fmt % args + "\n")


def main() -> None:
    parser = argparse.ArgumentParser(description="Prism Preflight prototype")
    parser.add_argument("--port", type=int, default=8093)
    parser.add_argument("--check", metavar="URL")
    parser.add_argument("--allow-private", action="store_true")
    args = parser.parse_args()

    if args.check:
        print(json.dumps(check_url(args.check, allow_private=args.allow_private), ensure_ascii=False, indent=2))
        return

    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    print(f"Prism Preflight: http://127.0.0.1:{args.port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
