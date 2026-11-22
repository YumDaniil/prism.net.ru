#!/usr/bin/env python3
"""Prism Preflight 0.4 — локальный чекер и статический сервер.

Запуск:
    python3 server.py
    открыть http://127.0.0.1:8093

Проверка без интерфейса:
    python3 server.py --check https://example.ru

Что нового в 0.4:
- обход сайта до 20 страниц по ссылкам и sitemap.xml;
- проверка битых внутренних ссылок;
- SSL: срок сертификата, HSTS, mixed content;
- security-заголовки;
- мобильный скриншот (если установлен Playwright);
- вес страницы и тяжёлые изображения;
- повторная проверка и сравнение отчётов в интерфейсе;
- экспорт JSON и CSV.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import os
import re
import secrets
import shutil
import socket
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import deque
from html.parser import HTMLParser
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

SITE_DIR = Path(__file__).resolve().parent
REPORTS_DIR = SITE_DIR / "report-files"
USER_AGENT = "PrismPreflight/0.4 (+prototype; public pages only)"
VERSION = "0.4"

MAX_PAGES = 20
MAX_LINK_CHECKS = 40
MAX_IMAGES_TO_WEIGH = 10
MAX_BODY_BYTES = 3_000_000
TIMEOUT = 12
SCREENSHOT_TIMEOUT = 18_000
REPORT_TTL_SECONDS = 24 * 60 * 60

BINARY_SUFFIXES = {
    ".jpg", ".jpeg", ".png", ".gif", ".webp", ".svg", ".ico", ".pdf",
    ".zip", ".rar", ".7z", ".mp4", ".mov", ".mp3", ".wav", ".woff",
    ".woff2", ".ttf", ".eot", ".css", ".js", ".json", ".xml",
}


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
        self.image_sources: list[str] = []
        self.viewport = ""
        self.lang = ""
        self.canonical = ""
        self.robots = ""
        self._in_title = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = {key.lower(): (value or "") for key, value in attrs}
        tag = tag.lower()

        if tag == "html":
            self.lang = attributes.get("lang", "").strip()
        elif tag == "title":
            self._in_title = True
        elif tag == "meta":
            name = attributes.get("name", "").lower()
            if name == "description":
                self.description = attributes.get("content", "").strip()
            elif name == "viewport":
                self.viewport = attributes.get("content", "").strip()
            elif name == "robots":
                self.robots = attributes.get("content", "").strip().lower()
        elif tag == "link":
            if attributes.get("rel", "").lower() == "canonical":
                self.canonical = attributes.get("href", "").strip()
        elif tag == "h1":
            self.h1 += 1
        elif tag == "img":
            self.images += 1
            source = attributes.get("src", "").strip()
            if source:
                self.image_sources.append(source)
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


def fetch(url: str, method: str = "GET", timeout: int = TIMEOUT) -> tuple[int, bytes, dict[str, str], str, float]:
    started = time.perf_counter()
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
            body = response.read(MAX_BODY_BYTES) if method != "HEAD" else b""
            headers = {key.lower(): value for key, value in response.headers.items()}
            return response.status, body, headers, response.geturl(), (time.perf_counter() - started) * 1000
    except urllib.error.HTTPError as error:
        body = error.read(500_000) if method != "HEAD" else b""
        headers = {key.lower(): value for key, value in error.headers.items()}
        return error.code, body, headers, error.geturl(), (time.perf_counter() - started) * 1000


def decode_html(body: bytes, headers: dict[str, str]) -> str:
    content_type = headers.get("content-type", "")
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


def clean_target(base_url: str, href: str) -> str | None:
    if href.startswith(("#", "mailto:", "tel:", "javascript:", "data:")):
        return None
    target = urllib.parse.urljoin(base_url, href)
    parsed = urllib.parse.urlparse(target)
    if parsed.scheme not in {"http", "https"}:
        return None
    if Path(parsed.path).suffix.lower() in BINARY_SUFFIXES:
        return None
    return urllib.parse.urlunparse(parsed._replace(fragment=""))


def check_target_url(base_url: str, href: str) -> tuple[str, int | None]:
    full_url = urllib.parse.urljoin(base_url, href)
    if not same_origin(base_url, full_url):
        return full_url, None
    try:
        status, _, _, _, _ = fetch(full_url, method="HEAD", timeout=8)
        if status in {405, 501}:
            status, _, _, _, _ = fetch(full_url, method="GET", timeout=8)
        return full_url, status
    except Exception:
        return full_url, None


def certificate_info(url: str) -> dict | None:
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme != "https" or not parsed.hostname:
        return None
    port = parsed.port or 443
    try:
        context = ssl.create_default_context()
        with socket.create_connection((parsed.hostname, port), timeout=8) as sock:
            with context.wrap_socket(sock, server_hostname=parsed.hostname) as wrapped:
                cert = wrapped.getpeercert()
        not_after = cert.get("notAfter", "")
        expires_at = ssl.cert_time_to_seconds(not_after)
        days = int((expires_at - time.time()) / 86400)
        return {"days": days, "not_after": not_after}
    except Exception:
        return None


def security_headers(headers: dict[str, str]) -> list[str]:
    required = [
        ("strict-transport-security", "HSTS"),
        ("content-security-policy", "CSP"),
        ("x-content-type-options", "X-Content-Type-Options"),
        ("referrer-policy", "Referrer-Policy"),
        ("x-frame-options", "X-Frame-Options"),
    ]
    return [label for key, label in required if not headers.get(key)]


def mixed_content(html: str, page_url: str) -> int:
    if urllib.parse.urlparse(page_url).scheme != "https":
        return 0
    return len(re.findall(r"""(?:src|href)\s*=\s*["']http://[^"']+""", html, re.I))


def sitemap_urls(base_url: str) -> list[str]:
    target = urllib.parse.urljoin(base_url, "/sitemap.xml")
    try:
        status, body, _, _, _ = fetch(target, timeout=8)
    except Exception:
        return []
    if not 200 <= status < 400:
        return []
    text = body.decode("utf-8", errors="replace")
    found = re.findall(r"<loc>\s*([^<\s]+)\s*</loc>", text, re.I)
    result: list[str] = []
    for link in found:
        link = link.strip()
        if same_origin(base_url, link):
            result.append(urllib.parse.urlunparse(urllib.parse.urlparse(link)._replace(fragment="")))
    return result


def capture_mobile_screenshot(url: str) -> tuple[str | None, str | None]:
    """Снимок мобильной версии. Playwright — необязательная зависимость."""
    if os.environ.get("DISABLE_SCREENSHOTS") == "1":
        return None, "скриншоты отключены"
    try:
        from playwright.sync_api import sync_playwright
    except Exception:
        return None, "Playwright не установлен"

    token = secrets.token_hex(8)
    out_dir = REPORTS_DIR / token
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / "mobile.png"
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page(
                viewport={"width": 390, "height": 844},
                device_scale_factor=2,
                is_mobile=True,
            )
            page.goto(url, wait_until="networkidle", timeout=SCREENSHOT_TIMEOUT)
            page.screenshot(path=str(target), full_page=False)
            browser.close()
        return f"/report-files/{token}/mobile.png", None
    except Exception as error:
        shutil.rmtree(out_dir, ignore_errors=True)
        return None, str(error)[:180]


def cleanup_reports() -> None:
    if not REPORTS_DIR.exists():
        return
    deadline = time.time() - REPORT_TTL_SECONDS
    for child in REPORTS_DIR.iterdir():
        try:
            if child.is_dir() and child.stat().st_mtime < deadline:
                shutil.rmtree(child, ignore_errors=True)
        except OSError:
            continue


def merge_findings(findings: list[dict]) -> list[dict]:
    merged: dict[tuple[str, str, str], dict] = {}
    for item in findings:
        key = (item["severity"], item["category"], item["title"])
        if key not in merged:
            merged[key] = {**item, "_pages": [item.get("page", "")]}
            continue
        current = merged[key]
        page = item.get("page", "")
        if page and page not in current["_pages"]:
            current["_pages"].append(page)
        current["detail"] = item.get("detail", current["detail"])

    result: list[dict] = []
    for item in merged.values():
        pages = [p for p in item.pop("_pages", []) if p]
        if len(pages) > 1:
            item["page"] = f"{pages[0]} и ещё {len(pages) - 1}"
            item["detail"] = f"{item['detail']} Встречается на {len(pages)} страницах."
        result.append(item)
    return result


def add_issue(
    findings: list[dict],
    severity: str,
    category: str,
    title: str,
    detail: str,
    page: str,
    fix: str,
) -> None:
    findings.append({
        "severity": severity,
        "category": category,
        "title": title,
        "detail": detail,
        "page": page,
        "fix": fix,
    })


def check_page(url: str, html: str, status: int, headers: dict[str, str], elapsed_ms: float) -> tuple[list[dict], PageParser]:
    findings: list[dict] = []
    parsed = PageParser()
    if html:
        try:
            parsed.feed(html)
        except Exception:
            pass

    if status >= 400:
        add_issue(
            findings, "critical", "Доступность", "Страница отвечает ошибкой",
            f"Публичная страница возвращает HTTP {status}. Клиент увидит ошибку вместо сайта.",
            url, "Проверить маршрут, редирект или содержимое страницы.",
        )

    title = parsed.title.strip()
    if not title:
        add_issue(
            findings, "critical", "SEO", "Нет заголовка страницы",
            "В <title> пусто. Поиск и вкладка браузера не понимают, о чём страница.",
            url, "Добавить уникальный title до 65 символов.",
        )
    elif len(title) > 70:
        add_issue(
            findings, "warning", "SEO", "Слишком длинный title",
            f"Заголовок — {len(title)} символов, в выдаче он обрежется.",
            url, "Сократить до 55–65 символов и оставить главный запрос.",
        )

    if not parsed.description:
        add_issue(
            findings, "warning", "SEO", "Нет meta description",
            "Поисковые системы не получают описание страницы.",
            url, "Добавить описание на 120–160 символов.",
        )

    if parsed.h1 == 0:
        add_issue(
            findings, "warning", "Структура", "Нет H1",
            "На странице не найден главный заголовок.",
            url, "Добавить один H1, отражающий тему страницы.",
        )
    elif parsed.h1 > 1:
        add_issue(
            findings, "warning", "Структура", "Несколько H1",
            f"На странице {parsed.h1} главных заголовка. Это путает структуру документа.",
            url, "Оставить один H1, остальные понизить до H2.",
        )

    if parsed.images_without_alt:
        add_issue(
            findings, "warning", "Доступность", "Изображения без alt",
            f"У {parsed.images_without_alt} изображений нет описания. Это мешает скринридерам.",
            url, 'Добавить описание или alt="" для декоративных картинок.',
        )

    if parsed.forms and parsed.inputs and parsed.labels < parsed.inputs:
        add_issue(
            findings, "warning", "Формы", "У полей формы мало подписей",
            f"Полей: {parsed.inputs}, подписей: {parsed.labels}. Пользователю сложнее заполнять форму.",
            url, "Добавить label или aria-label к каждому полю.",
        )

    if parsed.robots and "noindex" in parsed.robots:
        add_issue(
            findings, "critical", "Индексация", "Страница закрыта от индексации",
            "В meta robots стоит noindex. Поисковые системы не покажут страницу.",
            url, "Убрать noindex для публичной страницы.",
        )

    if not parsed.viewport:
        add_issue(
            findings, "warning", "Мобильная версия", "Нет meta viewport",
            "Без viewport мобильный браузер покажет страницу как широкую desktop-версию.",
            url, "Добавить meta viewport с width=device-width.",
        )

    if not parsed.lang:
        add_issue(
            findings, "warning", "Доступность", "Не указан язык страницы",
            "У <html> нет атрибута lang. Скринридеры и поиск хуже понимают язык.",
            url, 'Указать lang="ru" или другой язык страницы.',
        )

    mixed = mixed_content(html, url)
    if mixed:
        add_issue(
            findings, "critical", "Безопасность", "Смешанный контент",
            f"На HTTPS-странице найдено {mixed} ссылок или ресурсов по HTTP.",
            url, "Перевести все ресурсы на HTTPS.",
        )

    if elapsed_ms > 1500:
        add_issue(
            findings, "warning", "Скорость", "Медленный первый ответ",
            f"Сервер отвечает {elapsed_ms / 1000:.1f} секунды.",
            url, "Проверить хостинг, кэш и размер первого ответа.",
        )

    return findings, parsed


def check_url(raw_url: str, allow_private: bool = False, max_pages: int = MAX_PAGES) -> dict:
    started = time.perf_counter()
    url = normalize_url(raw_url)
    host = urllib.parse.urlparse(url).hostname or ""
    if is_private_host(host) and not allow_private:
        raise ValueError("Локальные адреса отключены. Запустите с --allow-private для проверки своего сайта.")

    cleanup_reports()
    findings: list[dict] = []
    pages: list[dict] = []
    queued: deque[str] = deque([url])
    seen: set[str] = set()
    all_links: set[str] = set()
    root_headers: dict[str, str] = {}
    root_status = None
    total_html_bytes = 0

    if urllib.parse.urlparse(url).scheme != "https":
        add_issue(
            findings, "critical", "Безопасность", "Нет HTTPS",
            "Сайт открывается по HTTP. Браузеры помечают такие страницы как небезопасные.",
            url, "Подключить HTTPS и перенаправить HTTP на HTTPS.",
        )

    sitemap_seed = sitemap_urls(url)
    for candidate in sitemap_seed[:max_pages]:
        if candidate not in queued:
            queued.append(candidate)

    while queued and len(pages) < max_pages:
        current = queued.popleft()
        if current in seen:
            continue
        seen.add(current)
        try:
            status, body, headers, final_url, elapsed_ms = fetch(current)
        except Exception as error:
            add_issue(
                findings, "critical", "Доступность", "Сайт не ответил",
                f"Не удалось получить страницу: {error}",
                current, "Проверить адрес, DNS, SSL и доступность сервера.",
            )
            continue

        if current == url:
            root_headers = headers
            root_status = status
        total_html_bytes += len(body)
        html = decode_html(body, headers)
        page_findings, parsed = check_page(final_url or current, html, status, headers, elapsed_ms)
        findings.extend(page_findings)
        pages.append({
            "url": final_url or current,
            "status": status,
            "title": parsed.title.strip(),
            "h1": parsed.h1,
            "images": parsed.images,
            "forms": parsed.forms,
        })

        for href in parsed.links:
            target = clean_target(final_url or current, href)
            if not target or not same_origin(url, target):
                continue
            all_links.add(target)
            if target not in seen and len(queued) < max_pages * 4:
                queued.append(target)

    # Битые внутренние ссылки.
    broken: list[str] = []
    checked_links = 0
    for target in sorted(all_links):
        if checked_links >= MAX_LINK_CHECKS:
            break
        checked_links += 1
        full_url, link_status = check_target_url(url, target)
        if link_status is not None and link_status >= 400:
            path = urllib.parse.urlparse(full_url).path or "/"
            broken.append(f"{path} ({link_status})")

    if broken:
        add_issue(
            findings, "critical", "Ссылки", "Битые ссылки",
            f"Найдено {len(broken)} ссылок с ошибкой: " + ", ".join(broken[:6]),
            url, "Обновить адреса или убрать ссылки до сдачи.",
        )

    # SSL и security-заголовки.
    cert = certificate_info(url)
    if cert:
        days = cert["days"]
        if days < 0:
            add_issue(
                findings, "critical", "Безопасность", "SSL-сертификат истёк",
                f"Сертификат истёк {abs(days)} дней назад. Браузер покажет предупреждение.",
                url, "Продлить или перевыпустить сертификат.",
            )
        elif days <= 14:
            add_issue(
                findings, "critical", "Безопасность", "SSL-сертификат скоро истечёт",
                f"До окончания сертификата осталось {days} дней.",
                url, "Продлить сертификат до истечения срока.",
            )
        elif days <= 30:
            add_issue(
                findings, "warning", "Безопасность", "SSL-сертификат истекает",
                f"До окончания сертификата осталось {days} дней.",
                url, "Запланировать продление сертификата.",
            )
    elif urllib.parse.urlparse(url).scheme == "https":
        add_issue(
            findings, "warning", "Безопасность", "Не удалось проверить SSL",
            "Не получилось прочитать сертификат. Проверьте цепочку и настройки TLS вручную.",
            url, "Проверить сертификат и TLS на сервере.",
        )

    missing_headers = security_headers(root_headers)
    if missing_headers:
        add_issue(
            findings, "warning", "Безопасность", "Нет security-заголовков",
            "Не найдены: " + ", ".join(missing_headers) + ".",
            url, "Добавить заголовки HSTS, CSP, X-Content-Type-Options, Referrer-Policy и X-Frame-Options.",
        )

    for path, label in (("/robots.txt", "robots.txt"), ("/sitemap.xml", "sitemap.xml")):
        target = urllib.parse.urljoin(url, path)
        try:
            code, _, _, _, _ = fetch(target, method="GET", timeout=8)
            exists = 200 <= code < 400
        except Exception:
            exists = False
        if not exists:
            add_issue(
                findings, "warning", "Индексация", f"Нет {label}",
                f"{path} не отвечает. Поисковые системы будут медленнее находить страницы.",
                target, "Создать файл и добавить ссылку в robots.txt.",
            )

    # Вес HTML и изображений (верхняя оценка).
    image_bytes = 0
    if pages:
        try:
            _, body, _, _, _ = fetch(url)
            root_html = decode_html(body, root_headers)
            parser = PageParser()
            parser.feed(root_html)
            for source in parser.image_sources[:MAX_IMAGES_TO_WEIGH]:
                image_url = urllib.parse.urljoin(url, source)
                if not same_origin(url, image_url):
                    continue
                try:
                    code, _, image_headers, _, _ = fetch(image_url, method="HEAD", timeout=6)
                    if 200 <= code < 400:
                        image_bytes += int(image_headers.get("content-length", "0") or 0)
                except Exception:
                    continue
        except Exception:
            pass
    page_weight_kb = round((total_html_bytes + image_bytes) / 1024)
    if page_weight_kb > 2500:
        add_issue(
            findings, "warning", "Скорость", "Тяжёлая страница",
            f"Вес HTML и изображений — около {page_weight_kb} КБ. На мобильном интернете это заметно.",
            url, "Сжать изображения и уменьшить размер страницы.",
        )

    mobile_screenshot, screenshot_error = capture_mobile_screenshot(url)

    findings = merge_findings(findings)
    critical = sum(1 for item in findings if item["severity"] == "critical")
    warning = sum(1 for item in findings if item["severity"] == "warning")
    score = max(0, min(100, 100 - critical * 12 - warning * 4))
    elapsed = time.perf_counter() - started
    duration = f"{elapsed:.1f}".replace(".", ",") + " с"

    return {
        "url": url,
        "agency": "Ваша студия",
        "score": score,
        "pages": len(pages),
        "duration": duration,
        "generatedAt": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "demo": False,
        "findings": findings,
        "meta": {
            "status": root_status,
            "title": pages[0]["title"] if pages else "",
            "pages_checked": len(pages),
            "links_checked": checked_links,
            "broken_links": broken,
            "images": sum(page["images"] for page in pages),
            "forms": sum(page["forms"] for page in pages),
            "ssl_days": cert["days"] if cert else None,
            "ssl_not_after": cert["not_after"] if cert else None,
            "security_headers_missing": missing_headers,
            "mobile_screenshot": mobile_screenshot,
            "mobile_screenshot_error": screenshot_error,
            "page_weight_kb": page_weight_kb,
            "sitemap_pages": len(sitemap_seed),
        },
    }


def report_to_csv(report: dict) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["severity", "category", "title", "detail", "page", "fix"])
    for item in report.get("findings", []):
        writer.writerow([
            item.get("severity", ""),
            item.get("category", ""),
            item.get("title", ""),
            item.get("detail", ""),
            item.get("page", ""),
            item.get("fix", ""),
        ])
    return buffer.getvalue()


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
            self._json({"status": "ok", "service": "prism-preflight", "version": VERSION})
            return
        if parsed.path == "/check":
            params = urllib.parse.parse_qs(parsed.query)
            raw_url = (params.get("url") or [""])[0]
            try:
                max_pages = int((params.get("pages") or [str(MAX_PAGES)])[0])
                max_pages = max(1, min(30, max_pages))
                result = check_url(
                    raw_url,
                    allow_private=os.environ.get("ALLOW_PRIVATE") == "1",
                    max_pages=max_pages,
                )
                self._json(result)
            except ValueError as error:
                self._json({"error": str(error)}, status=400)
            except Exception as error:
                self._json({"error": f"Ошибка проверки: {error}"}, status=500)
            return
        if parsed.path == "/export.csv":
            params = urllib.parse.parse_qs(parsed.query)
            report_json = (params.get("report") or [""])[0]
            try:
                report = json.loads(report_json)
                data = report_to_csv(report).encode("utf-8-sig")
                self.send_response(200)
                self.send_header("Content-Type", "text/csv; charset=utf-8")
                self.send_header("Content-Disposition", 'attachment; filename="preflight-report.csv"')
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
            except Exception as error:
                self._json({"error": str(error)}, status=400)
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
    parser = argparse.ArgumentParser(description="Prism Preflight 0.4")
    parser.add_argument("--port", type=int, default=8093)
    parser.add_argument("--check", metavar="URL")
    parser.add_argument("--allow-private", action="store_true")
    parser.add_argument("--pages", type=int, default=MAX_PAGES)
    args = parser.parse_args()

    if args.check:
        print(json.dumps(
            check_url(args.check, allow_private=args.allow_private, max_pages=args.pages),
            ensure_ascii=False,
            indent=2,
        ))
        return

    cleanup_reports()
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    print(f"Prism Preflight {VERSION}: http://127.0.0.1:{args.port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
