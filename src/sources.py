"""Загрузка источника: локальный файл, ссылка или сырой текст."""

from __future__ import annotations

from pathlib import Path
from typing import Any

MAX_TEXT_LEN = 60_000  # обрезаем слишком длинные статьи (символы)


def read_file(path: str | Path) -> str:
    """Читает текст источника из локального файла (utf-8)."""
    text = Path(path).read_text(encoding="utf-8")
    return text[:MAX_TEXT_LEN]


def fetch_url(url: str, timeout: float = 30.0) -> str:
    """Загружает страницу по ссылке и извлекает основной текст.

    При доступном пакете trafilatura извлекается чистый текст статьи;
    без него используется «сырой» текст страницы с удалёнными тегами.
    """
    import httpx

    response = httpx.get(url, timeout=timeout, follow_redirects=True)
    response.raise_for_status()
    html = response.text
    try:
        import trafilatura  # type: ignore[import-not-found]

        extracted = trafilatura.extract(html)
        if extracted:
            return extracted[:MAX_TEXT_LEN]
    except ImportError:
        pass
    # грубый fallback: без HTML-тегов, со свёрнутыми пробелами
    import re

    raw = re.sub(r"<script[\s\S]*?</script>|<style[\s\S]*?</style>", " ", html)
    raw = re.sub(r"<[^>]+>", " ", raw)
    return re.sub(r"\s+", " ", raw).strip()[:MAX_TEXT_LEN]


def load(
    text: str | None = None,
    file: str | None = None,
    url: str | None = None,
) -> str:
    """Возвращает текст источника из первого заданного вектора.

    Приоритет: text > file > url. Если ничего не задано — ValueError.
    """
    if text:
        return text[:MAX_TEXT_LEN]
    if file:
        return read_file(file)
    if url:
        return fetch_url(url)
    raise ValueError("источник не задан: укажите --text, --file или --url")


def normalize_title(title: str | None, page: dict[str, Any] | None) -> str:
    """Заголовок источника: явный title имеет приоритет."""
    if title:
        return title
    return str((page or {}).get("title", "")).strip() or "Юридическая новость"
