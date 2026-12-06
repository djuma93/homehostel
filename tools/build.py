"""Сборка сайта перед публикацией. Запуск из корня репозитория: python3 tools/build.py

1. Главная: русский текст из I18N вписывается прямо в HTML (поисковики, превью в WhatsApp
   и посетители без JavaScript видят содержимое, а не пустые блоки). Скрипт на странице
   потом сам перерисовывает текст, поэтому сборку можно запускать повторно.
2. Каждой странице ставится политика безопасности (CSP) с хешем встроенного скрипта:
   браузер выполнит только этот скрипт и ничего постороннего.
3. Проверка: нет ли незаполненных {{...}} (реквизиты ИП и т.п.).

Нужен Python с пакетом playwright и браузер Chromium.
"""
import base64
import hashlib
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
PAGES = ["index.html", "privacy.html", "rules.html", "404.html"]  # учёт (uchet/) не трогаем
API_HOSTS = "https://script.google.com https://script.googleusercontent.com"
CSP_META = re.compile(r'(<meta http-equiv="Content-Security-Policy" content=")[^"]*(">)')
INLINE_JS = re.compile(r"<script(?![^>]*\bsrc=)(?![^>]*application/ld\+json)[^>]*>(.*?)</script>", re.S)


def csp_for(html: str) -> str:
    hashes = ["'sha256-%s'" % base64.b64encode(hashlib.sha256(m.encode()).digest()).decode()
              for m in INLINE_JS.findall(html)]
    script = " ".join(hashes) if hashes else "'none'"
    connect = "'self' " + API_HOSTS if hashes else "'none'"
    return "; ".join([
        "default-src 'self'",
        "script-src " + script,
        "style-src 'self' 'unsafe-inline'",
        "img-src 'self' data:",
        "font-src 'self'",
        "connect-src " + connect,
        "manifest-src 'self'",
        "object-src 'none'",
        "frame-src 'none'",
        "base-uri 'none'",
        "form-action 'none'",
        "upgrade-insecure-requests",
    ])


def set_csp(html: str) -> str:
    if not CSP_META.search(html):
        sys.exit("Нет строки <meta http-equiv=\"Content-Security-Policy\"> — сборка остановлена.")
    return CSP_META.sub(lambda m: m.group(1) + csp_for(html) + m.group(2), html, count=1)


def prerender(path: pathlib.Path) -> str:
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(locale="ru-RU")
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.route("https://script.google.com/**", lambda r: r.abort())  # без живого сервера
        page.goto(path.as_uri())
        page.wait_for_function("document.getElementById('amenList').children.length > 0")
        html = "<!DOCTYPE html>\n" + page.evaluate("document.documentElement.outerHTML")
        browser.close()
    if errors:
        sys.exit("Ошибки JavaScript при сборке: " + "; ".join(errors))
    # часы в шапке меняются каждую минуту: в HTML оставляем только «Открыто круглосуточно»
    html = re.sub(r'(<span id="openText">)[^<]*(</span>)', r"\1Открыто круглосуточно\2", html)
    html = re.sub(r'(<input id="fDate" type="date") min="[^"]*"', r"\1", html)
    return html


def main() -> None:
    index = ROOT / "index.html"
    index.write_text(set_csp(index.read_text(encoding="utf-8")), encoding="utf-8")
    baked = prerender(index)
    before = INLINE_JS.findall(index.read_text(encoding="utf-8"))
    if INLINE_JS.findall(baked) != before:
        sys.exit("Скрипт изменился при сборке — так быть не должно, сборка остановлена.")
    index.write_text(set_csp(baked), encoding="utf-8")
    for name in PAGES[1:]:
        f = ROOT / name
        f.write_text(set_csp(f.read_text(encoding="utf-8")), encoding="utf-8")
    left = sorted({m for n in PAGES for m in re.findall(r"\{\{[A-Z_]+\}\}", (ROOT / n).read_text(encoding="utf-8"))})
    print("Готово:", ", ".join(PAGES))
    if left:
        print("ВНИМАНИЕ: не заполнены", ", ".join(left), "— до публикации вписать реквизиты.")


if __name__ == "__main__":
    main()
