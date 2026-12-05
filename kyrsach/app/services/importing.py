import csv
import io
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from openpyxl import load_workbook
from sqlalchemy.orm import Session


@dataclass(frozen=True)
class ImportRow:
    row_number: int
    values: dict[str, str]


@dataclass(frozen=True)
class ImportRowError:
    row_number: int
    message: str


@dataclass(frozen=True)
class ImportPreview:
    valid_rows: tuple[ImportRow, ...]
    errors: tuple[ImportRowError, ...]


class ImportFormatError(ValueError):
    """Файл импорта имеет неподдерживаемый формат или заголовки."""


class ImportConfirmationError(ValueError):
    """Предпросмотр содержит ошибки и не может быть подтверждён."""


def _normalize_cell(value: Any) -> str:
    if value is None:
        return ""
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return str(value).strip()


def _read_rows(data: bytes, suffix: str) -> tuple[list[str], list[tuple[int, list[str]]]]:
    if suffix == ".csv":
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError as error:
            raise ImportFormatError("CSV должен быть сохранён в кодировке UTF-8.") from error
        sample = text[:4096]
        try:
            delimiter = csv.Sniffer().sniff(sample, delimiters=",;\t").delimiter
        except csv.Error:
            delimiter = ","
        reader = csv.reader(io.StringIO(text), delimiter=delimiter)
        raw_rows = list(reader)
        if not raw_rows:
            raise ImportFormatError("Файл импорта пуст.")
        return [cell.strip() for cell in raw_rows[0]], [
            (number, row) for number, row in enumerate(raw_rows[1:], start=2)
        ]

    if suffix == ".xlsx":
        workbook = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        try:
            worksheet = workbook.active
            iterator = worksheet.iter_rows(values_only=True)
            header_row = next(iterator, None)
            if header_row is None:
                raise ImportFormatError("Файл импорта пуст.")
            headers = [_normalize_cell(value) for value in header_row]
            rows = [
                (number, [_normalize_cell(value) for value in row])
                for number, row in enumerate(iterator, start=2)
            ]
            return headers, rows
        finally:
            workbook.close()

    raise ImportFormatError("Поддерживаются только файлы CSV и XLSX.")


def preview_import(
    data: bytes,
    filename: str,
    *,
    required_columns: Sequence[str],
    validate_row: Callable[[Mapping[str, str], int], Iterable[str]],
) -> ImportPreview:
    """Читает CSV/XLSX и проверяет каждую непустую строку без записи в БД."""
    headers, rows = _read_rows(data, Path(filename).suffix.lower())
    if not headers or any(not header for header in headers):
        raise ImportFormatError("У каждой колонки должно быть непустое название.")
    if len(set(headers)) != len(headers):
        raise ImportFormatError("Названия колонок не должны повторяться.")

    missing_columns = set(required_columns) - set(headers)
    if missing_columns:
        columns = ", ".join(sorted(missing_columns))
        raise ImportFormatError(f"В файле отсутствуют обязательные колонки: {columns}.")

    valid_rows: list[ImportRow] = []
    errors: list[ImportRowError] = []
    for row_number, cells in rows:
        if not any(_normalize_cell(value) for value in cells):
            continue
        values = {
            header: _normalize_cell(cells[index]) if index < len(cells) else ""
            for index, header in enumerate(headers)
        }
        row_errors = tuple(validate_row(values, row_number))
        if row_errors:
            errors.append(ImportRowError(row_number, "; ".join(row_errors)))
        else:
            valid_rows.append(ImportRow(row_number, values))
    return ImportPreview(tuple(valid_rows), tuple(errors))


def confirm_import(
    db: Session,
    preview: ImportPreview,
    apply_row: Callable[[Session, Mapping[str, str], int], None],
) -> int:
    """Применяет проверенные строки только при отдельном вызове подтверждения."""
    if preview.errors:
        raise ImportConfirmationError(
            "Исправьте ошибки предпросмотра перед подтверждением импорта."
        )

    with db.begin_nested():
        for row in preview.valid_rows:
            apply_row(db, row.values, row.row_number)
        db.flush()
    return len(preview.valid_rows)
