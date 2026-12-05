import csv
import io
from collections.abc import Iterable, Mapping, Sequence
from datetime import date, datetime
from typing import Any

from openpyxl import Workbook


def _safe_text(value: Any) -> Any:
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, str) and value.lstrip(" \t\r\n")[:1] in {"=", "+", "-", "@"}:
        return "'" + value
    return value


def export_csv(
    rows: Iterable[Mapping[str, Any]], headers: Sequence[str]
) -> bytes:
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=headers, extrasaction="ignore")
    writer.writeheader()
    for row in rows:
        writer.writerow({key: _safe_text(row.get(key, "")) for key in headers})
    return output.getvalue().encode("utf-8-sig")


def export_xlsx(
    rows: Iterable[Mapping[str, Any]], headers: Sequence[str]
) -> bytes:
    workbook = Workbook(write_only=True)
    worksheet = workbook.create_sheet(title="Данные")
    worksheet.append(list(headers))
    for row in rows:
        worksheet.append([_safe_text(row.get(key, "")) for key in headers])

    output = io.BytesIO()
    workbook.save(output)
    return output.getvalue()
