"""Отраслевой классификатор: определение одного из семи треков LawFeed.

Работает офлайн, без LLM: взвешенный подсчёт ключевых слов. Для MVP
этого достаточно; позже можно дополнить классификацией через модель.
"""

from __future__ import annotations

from dataclasses import dataclass, field

TRACKS: dict[str, str] = {
    "civil": "Гражданское право",
    "land": "Земельное право",
    "labor": "Трудовое право",
    "family": "Семейное право",
    "ecology": "Экологическое право",
    "civil_procedure": "Гражданский процесс",
    "arbitration": "Арбитражный процесс",
}

# Подстрочные ключи (искать только по тексту, приведённому к нижнему регистру)
_KEYWORDS: dict[str, tuple[str, ...]] = {
    "civil": (
        "гк рф", "гражданск", "договор", "сделк", "обязательств",
        "потребитель", "аренд", "купли-продажи", "подряд", "услуг", "неустойк",
    ),
    "land": (
        "зк рф", "земельн", "земельный участок", "паи", "пай ", "сельхозземл",
        "землеустройств",
    ),
    "labor": (
        "тк рф", "трудов", "работодател", "увольнен", "сокращени",
        "охрана труда", "заработн",
    ),
    "family": (
        "ск рф", "семейн", "алимент", "брак", "супруг", "раздел имущества",
        "место жительства детей",
    ),
    "ecology": (
        "эколог", "недропользовани", "водопользовани", "природопользовани",
        "окружающ", "недр",
    ),
    "civil_procedure": (
        "гпк", "гпк рф", "суд общей юрисдикции", "соою", "мировой судья",
        "исковое", "гражданское дело",
    ),
    "arbitration": (
        "апк", "арбитражн", "коммерческ", "оспаривани", "госорган",
        "корпоратив", "предпринимател",
    ),
}

# Минимальный порог релевантности (число совпадений ключей)
_THRESHOLD = 2


@dataclass
class Classification:
    """Результат классификации источника."""

    track: str | None  # ключ из TRACKS или None, если тема вне треков
    label: str | None = None  # человекочитаемое название отрасли
    scores: dict[str, int] = field(default_factory=dict)

    @property
    def is_legal(self) -> bool:
        return self.track is not None


def classify(text: str) -> Classification:
    """Классифицирует текст по одному из 7 треков или отсекает как не юридический."""
    lowered = text.lower()
    scores = {
        track: sum(lowered.count(key) for key in keys)
        for track, keys in _KEYWORDS.items()
    }
    if not scores or max(scores.values()) < _THRESHOLD:
        return Classification(track=None, label=None, scores=scores)
    best = max(scores, key=scores.get)  # type: ignore[arg-type]
    return Classification(track=best, label=TRACKS[best], scores=scores)
