"""Модели и валидация пакета публикаций по схеме social-content/v1."""

from __future__ import annotations

import json
from pathlib import Path

from pydantic import BaseModel, Field, field_validator, model_validator

SCHEMA_VERSION = "social-content/v1"
REQUIRED_PLATFORMS = ("telegram", "instagram", "x", "tiktok", "vk")

# Требования площадок (длина, из SKILL/skills/lawfeed).
PLATFORM_SPECS: dict[str, dict[str, int | str]] = {
    "telegram": {"name": "Telegram", "min_chars": 800, "max_chars": 1500},
    "instagram": {"name": "Instagram", "min_words": 100, "max_words": 200},
    "x": {"name": "X", "max_chars": 28000},
    "tiktok": {"name": "TikTok", "min_words": 50, "max_words": 120},
    "vk": {"name": "ВКонтакте", "min_chars": 700, "max_chars": 1500},
}


class SourceMeta(BaseModel):
    """Метаданные источника новости."""

    title: str = Field(min_length=1)
    url: str | None = None
    published_at: str | None = None


class PlatformContent(BaseModel):
    """Текст поста одной площадки."""

    content: str = Field(min_length=1)

    @field_validator("content")
    @classmethod
    def not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("content не может быть пустой строкой")
        return value


class SocialContent(BaseModel):
    """Корневой пакет публикаций по одной новости."""

    schema_version: str = SCHEMA_VERSION
    source: SourceMeta | None = None
    image_prompt: str = ""
    platforms: dict[str, PlatformContent]

    @field_validator("schema_version")
    @classmethod
    def fix_version(cls, value: str) -> str:
        if value != SCHEMA_VERSION:
            raise ValueError(f"ожидается schema_version={SCHEMA_VERSION!r}, получено {value!r}")
        return value

    @model_validator(mode="after")
    def check_platforms(self) -> "SocialContent":
        missing = [p for p in REQUIRED_PLATFORMS if p not in self.platforms]
        if missing:
            raise ValueError(f"отсутствуют обязательные площадки: {', '.join(missing)}")
        extra = [p for p in self.platforms if p not in PLATFORM_SPECS]
        if extra:
            raise ValueError(f"неизвестные площадки: {', '.join(extra)}")
        return self

    # ---------- проверка длин по ТЗ площадок ----------

    def length_violations(self) -> list[str]:
        """Возвращает список нарушений длин (пустой список — всё в норме)."""
        problems: list[str] = []
        for key, content_obj in self.platforms.items():
            spec = PLATFORM_SPECS[key]
            name = str(spec["name"])
            text = content_obj.content
            chars = len(text)
            words = len(text.split())
            if "min_chars" in spec and chars < int(spec["min_chars"]):
                problems.append(f"{name}: {chars} символов, минимум {spec['min_chars']}")
            if "max_chars" in spec and chars > int(spec["max_chars"]):
                problems.append(f"{name}: {chars} символов, максимум {spec['max_chars']}")
            if "min_words" in spec and words < int(spec["min_words"]):
                problems.append(f"{name}: {words} слов, минимум {spec['min_words']}")
            if "max_words" in spec and words > int(spec["max_words"]):
                problems.append(f"{name}: {words} слов, максимум {spec['max_words']}")
        return problems


def load_package(path: str | Path) -> SocialContent:
    """Читает JSON-файл пакета и валидирует его по схеме."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return SocialContent.model_validate(data)
