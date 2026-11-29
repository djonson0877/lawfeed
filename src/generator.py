"""Генерация пакета постов через LLM (Claude API) и сохранение в posts/.

Системный промпт берётся из prompts/styles.md; модель задаётся в
config.yaml (или через CLI). Ключ API — переменная окружения
ANTHROPIC_API_KEY.
"""

from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path
from typing import Any, Callable

from .classifier import Classification, classify
from .schema import SCHEMA_VERSION, SocialContent

REPO_ROOT = Path(__file__).resolve().parents[1]
SYSTEM_PROMPT_FILE = REPO_ROOT / "prompts" / "styles.md"
DEFAULT_MODEL = "claude-sonnet-5-5"

_TRANSLIT = {
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "e",
    "ж": "zh", "з": "z", "и": "i", "й": "y", "к": "k", "л": "l", "м": "m",
    "н": "n", "о": "o", "п": "p", "р": "r", "с": "s", "т": "t", "у": "u",
    "ф": "f", "х": "h", "ц": "ts", "ч": "ch", "ш": "sh", "щ": "sch",
    "ъ": "", "ы": "y", "ь": "", "э": "e", "ю": "yu", "я": "ya",
}


def load_system_prompt() -> str:
    if not SYSTEM_PROMPT_FILE.exists():
        raise FileNotFoundError(
            f"не найден системный промпт: {SYSTEM_PROMPT_FILE}"
        )
    return SYSTEM_PROMPT_FILE.read_text(encoding="utf-8")


def load_model_name() -> str:
    """Название модели из config.yaml (клавиши generator.model), либо DEFAULT_MODEL."""
    config = REPO_ROOT / "config.yaml"
    if config.exists():
        try:
            import yaml  # type: ignore[import-untyped]

            data = yaml.safe_load(config.read_text(encoding="utf-8")) or {}
            model = data.get("generator", {}).get("model")
            if isinstance(model, str) and model.strip():
                return model.strip()
        except Exception:  # noqa: BLE001 — при битом config.yaml молча берём дефолт
            pass
    return DEFAULT_MODEL


def build_user_message(source_text: str, title: str | None, url: str | None) -> str:
    parts = [f"Тема: {title or 'юридическая новость'}."]
    if url:
        parts.append(f"Источник: {url}.")
    parts.append("Текст источника между тройными кавычками:")
    parts.append(f'<<<\n{source_text}\n>>>')
    parts.append(
        "Верни только JSON по схеме social-content/v1 без текста до или после. "
        f"Поле schema_version должно быть равно {SCHEMA_VERSION!r}. "
        "Заполни все пять площадок (telegram, instagram, x, tiktok, vk), "
        "image_prompt и блок source."
    )
    return "\n\n".join(parts)


def call_llm(
    system_prompt: str,
    user_message: str,
    model: str,
    max_tokens: int = 8000,
) -> str:
    import anthropic

    client = anthropic.Anthropic()  # ключ читается из ANTHROPIC_API_KEY
    response = client.messages.create(
        model=model,
        max_tokens=max_tokens,
        system=system_prompt,
        messages=[{"role": "user", "content": user_message}],
    )
    return "".join(block.text for block in response.content)


def extract_json(text: str) -> dict[str, Any]:
    """Извлекает первый JSON-объект из ответа модели (с учётом ```-блоков)."""
    cleaned = text.strip()
    for chunk in cleaned.split("```"):
        cleaned_chunk = chunk.strip()
        if cleaned_chunk.startswith("json"):
            cleaned_chunk = cleaned_chunk[4:].strip()
        if cleaned_chunk.startswith("{"):
            cleaned = cleaned_chunk
            break
    start, end = cleaned.find("{"), cleaned.rfind("}")
    if start == -1 or end == -1:
        raise ValueError("модель не вернула JSON — повторите генерацию")
    return json.loads(cleaned[start : end + 1])


def slugify(title: str) -> str:
    """Кириллица → латиница, разделитель '-', не длиннее 60 символов."""
    chars: list[str] = []
    for ch in title.lower():
        if ch.isascii():
            chars.append(ch if ch.isalnum() else "-")
        else:
            chars.append(_TRANSLIT.get(ch, "-"))
    slug = re.sub(r"-+", "-", "".join(chars)).strip("-")
    return (slug[:60].rstrip("-")) or "news"


def make_package_path(title: str, out_dir: str | Path = "posts") -> Path:
    today = date.today().isoformat()
    return Path(out_dir) / f"{today}-{slugify(title)}-social-content.json"


def generate(
    source_text: str,
    title: str | None = None,
    url: str | None = None,
    published_at: str | None = None,
    model: str | None = None,
    max_tokens: int = 8000,
    on_call: Callable[[str, str, str], str] | None = None,
) -> dict[str, Any]:
    """Полный проход: классификация → LLM → валидация.

    on_call — точка подмены вызова модели (для тестов); по умолчанию
    реальный вызов Claude API.

    Возвращает словарь:
      {"classification": Classification, "package": SocialContent,
       "raw": str, "model": str}
    """
    classification = classify(source_text)
    if not classification.is_legal:
        raise SystemExit(
            "источник вне отраслевых треков (civil, land, labor, family, "
            "ecology, civil_procedure, arbitration) — генерация отменена"
        )

    model = model or load_model_name()
    system_prompt = load_system_prompt()
    user_message = build_user_message(source_text, title, url)
    if on_call is not None:
        raw = on_call(system_prompt, user_message, model)
    else:
        raw = call_llm(system_prompt, user_message, model, max_tokens)

    data = extract_json(raw)
    data.setdefault("schema_version", SCHEMA_VERSION)
    if title and isinstance(data.get("source"), dict):
        data["source"].setdefault("title", title)
        if url:
            data["source"].setdefault("url", url)
        if published_at:
            data["source"].setdefault("published_at", published_at)
    package = SocialContent.model_validate(data)
    return {"classification": classification, "package": package, "raw": raw, "model": model}
