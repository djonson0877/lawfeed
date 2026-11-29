"""CLI ЮрФид (LawFeed): process, validate, export.

Запуск из корня репозитория:

    python -m src.cli process --file news.txt
    python -m src.cli validate posts/2026-11-29-...-social-content.json
    python -m src.cli export posts/2026-11-29-...-social-content.json --platform telegram
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .generator import generate, make_package_path
from .schema import PLATFORM_SPECS, SocialContent, load_package
from .sources import load


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="lawfeed",
        description="ЮрФид (LawFeed) — автогенератор юридических постов для соцсетей",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    # process
    process = subparsers.add_parser("process", help="источник → пакет публикаций (JSON)")
    src_group = process.add_mutually_exclusive_group(required=True)
    src_group.add_argument("--text", help="текст новости прямо в аргументе")
    src_group.add_argument("--file", help="путь к файлу с текстом новости")
    src_group.add_argument("--url", help="ссылка на страницу новости")
    process.add_argument("--title", help="заголовок материала (если не в тексте)")
    process.add_argument("--published-at", help="дата публикации источника YYYY-MM-DD")
    process.add_argument("--model", help="название LLM-модели (иначе из config.yaml)")
    process.add_argument("--out-dir", default="posts", help="каталог результата (по умолчанию posts/)")

    # validate
    validate = subparsers.add_parser("validate", help="валидация JSON-пакета по схеме и длинам")
    validate.add_argument("path", help="путь к JSON-файлу пакета")

    # export
    export = subparsers.add_parser("export", help="вывести текст поста площадки в stdout")
    export.add_argument("path", help="путь к JSON-файлу пакета")
    export.add_argument(
        "--platform",
        choices=sorted(PLATFORM_SPECS),
        help="площадка (по умолчанию — все)",
    )

    return parser


def _cmd_process(args: argparse.Namespace) -> int:
    source_text = load(text=args.text, file=args.file, url=args.url)
    result = generate(
        source_text=source_text,
        title=args.title,
        url=args.url,
        published_at=args.published_at,
        model=args.model,
    )
    classification = result["classification"]
    package: SocialContent = result["package"]

    print(f"[классификатор] отрасль: {classification.label} (трек: {classification.track})")
    violations = package.length_violations()
    if violations:
        print("[валидация] предупреждения по длинам:")
        for item in violations:
            print(f"  - {item}")
    else:
        print("[валидация] длины всех площадок в норме")

    out_path = make_package_path(args.title or "news", args.out_dir)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(
        package.model_dump_json(indent=2),
        encoding="utf-8",
    )
    print(f"[результат] пакет сохранён: {out_path}")
    return 0


def _cmd_validate(args: argparse.Namespace) -> int:
    pkg = load_package(args.path)
    violations = pkg.length_violations()
    if violations:
        print("Схема валидна, но есть нарушения длин:")
        for item in violations:
            print(f"  - {item}")
        return 1
    print(f"OK: схема валидна, длины всех площадок в норме ({args.path})")
    return 0


def _cmd_export(args: argparse.Namespace) -> int:
    pkg = load_package(args.path)
    if args.platform:
        print(pkg.platforms[args.platform].content)
        return 0
    print(json.dumps({k: v.content for k, v in pkg.platforms.items()}, ensure_ascii=False, indent=2))
    return 0


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    handlers = {"process": _cmd_process, "validate": _cmd_validate, "export": _cmd_export}
    try:
        return handlers[args.command](args)
    except SystemExit as exc:  # от classifier: источник вне треков
        print(f"Ошибка: {exc}", file=sys.stderr)
        return 2
    except FileNotFoundError as exc:
        print(f"Ошибка: {exc}", file=sys.stderr)
        return 2
    except ValueError as exc:  # битый JSON, пустой источник
        print(f"Ошибка: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
