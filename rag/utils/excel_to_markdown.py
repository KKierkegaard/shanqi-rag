#
#  Copyright 2025 The InfiniFlow Authors. All Rights Reserved.
#
#  Shared Excel -> Markdown conversion used by spreadsheet parsing paths.
#

from io import BytesIO
import html


def _decode_text(binary: bytes) -> str:
    for encoding in ("utf-8-sig", "utf-8", "gb18030", "gbk", "latin1"):
        try:
            return binary.decode(encoding)
        except UnicodeDecodeError:
            continue
    return binary.decode("utf-8", errors="ignore")


def _normalize_text(value):
    if value is None:
        return ""
    return html.escape(str(value)).replace("\n", " ").strip()


def _trim_row(values):
    row = [_normalize_text(v) for v in values]
    while row and row[-1] == "":
        row.pop()
    return row


def _use_sparse_layout(rows):
    if not rows:
        return False

    max_width = max((len(r) for r in rows), default=0)
    non_empty_cells = sum(sum(1 for c in row if c) for row in rows)
    avg_non_empty = non_empty_cells / max(len(rows), 1)
    return max_width > 50 or (avg_non_empty and max_width > avg_non_empty * 3)


def _rows_to_sparse_text(title, rows):
    out = [f"## {title}\n"]
    if not rows:
        out.append("(empty sheet)")
        return "\n".join(out)

    headers = rows[0]
    data_rows = rows[1:] if len(rows) > 1 else []

    if not data_rows:
        out.append(" | ".join(headers))
        return "\n".join(out)

    for row_idx, row in enumerate(data_rows, start=2):
        cells = []
        for col_idx, value in enumerate(row, start=1):
            if not value:
                continue
            header = headers[col_idx - 1] if col_idx - 1 < len(headers) else ""
            key = header or f"Col{col_idx}"
            cells.append(f"{key}: {value}")
        if cells:
            out.append(f"- Row {row_idx}: " + " | ".join(cells))
    return "\n".join(out)


def _rows_to_markdown_table(title, rows):
    out = [f"## {title}\n"]
    if not rows:
        out.append("(empty sheet)")
        return "\n".join(out)

    width = max((len(r) for r in rows), default=0)
    if width == 0:
        out.append("(empty sheet)")
        return "\n".join(out)

    normalized = [row + [""] * (width - len(row)) for row in rows]
    header = normalized[0]
    out.append("| " + " | ".join(header) + " |")
    out.append("| " + " | ".join("---" for _ in range(width)) + " |")
    for row in normalized[1:]:
        out.append("| " + " | ".join(row) + " |")
    return "\n".join(out)


def _rows_to_text(title, rows):
    if _use_sparse_layout(rows):
        return _rows_to_sparse_text(title, rows)
    return _rows_to_markdown_table(title, rows)


def _rows_to_row_sections(title, rows):
    if not rows:
        return []

    headers = rows[0]
    data_rows = rows[1:] if len(rows) > 1 else []
    sections = []

    if not data_rows:
        line = " | ".join(cell for cell in headers if cell)
        return [f"工作表：{title}\n{line}"] if line else []

    for row_idx, row in enumerate(data_rows, start=2):
        cells = []
        for col_idx, value in enumerate(row, start=1):
            if not value:
                continue
            header = headers[col_idx - 1] if col_idx - 1 < len(headers) else ""
            key = header or f"列{col_idx}"
            cells.append(f"{key}: {value}")
        if cells:
            sections.append(f"工作表：{title}；行号：{row_idx}；" + "； ".join(cells))

    return sections


def excel_bytes_to_markdown(binary: bytes, filename: str) -> str:
    """
    Convert .xlsx (openpyxl) or .xls (xlrd) bytes to markdown text optimized
    for retrieval instead of visual fidelity.
    """
    if not binary:
        return ""

    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext == "csv":
        try:
            import csv

            rows = [_trim_row(row) for row in csv.reader(_decode_text(binary).splitlines())]
            while rows and not any(rows[-1]):
                rows.pop()
            return _rows_to_text(filename, rows)
        except Exception:
            pass

    try:
        import openpyxl

        wb = openpyxl.load_workbook(BytesIO(binary), data_only=True, read_only=True)
        md_parts = []
        for ws in wb.worksheets:
            rows = [_trim_row(values) for values in ws.iter_rows(values_only=True)]
            while rows and not any(rows[-1]):
                rows.pop()
            if not rows:
                continue
            md_parts.append(_rows_to_text(ws.title, rows))
            md_parts.append("")
        return "\n".join(md_parts).strip()
    except Exception:
        pass

    try:
        import xlrd

        wb = xlrd.open_workbook(file_contents=binary)
        md_parts = []
        for ws in wb.sheets():
            rows = [_trim_row(ws.row_values(i)) for i in range(ws.nrows)]
            while rows and not any(rows[-1]):
                rows.pop()
            if not rows:
                continue
            md_parts.append(_rows_to_text(ws.name, rows))
            md_parts.append("")
        return "\n".join(md_parts).strip()
    except Exception:
        return ""


def excel_bytes_to_row_sections(binary: bytes, filename: str) -> list[str]:
    """
    Convert .xlsx/.xls/.csv bytes to row-level text sections.

    This is used by RAG chunking. Each row becomes a normal text section and is
    later merged by the same chunk_token_num logic as other documents, avoiding
    giant spreadsheet chunks that swamp retrieval.
    """
    if not binary:
        return []

    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext == "csv":
        try:
            import csv

            rows = [_trim_row(row) for row in csv.reader(_decode_text(binary).splitlines())]
            while rows and not any(rows[-1]):
                rows.pop()
            return _rows_to_row_sections(filename, rows)
        except Exception:
            pass

    try:
        import openpyxl

        wb = openpyxl.load_workbook(BytesIO(binary), data_only=True, read_only=True)
        sections = []
        for ws in wb.worksheets:
            rows = [_trim_row(values) for values in ws.iter_rows(values_only=True)]
            while rows and not any(rows[-1]):
                rows.pop()
            sections.extend(_rows_to_row_sections(ws.title, rows))
        return sections
    except Exception:
        pass

    try:
        import xlrd

        wb = xlrd.open_workbook(file_contents=binary)
        sections = []
        for ws in wb.sheets():
            rows = [_trim_row(ws.row_values(i)) for i in range(ws.nrows)]
            while rows and not any(rows[-1]):
                rows.pop()
            sections.extend(_rows_to_row_sections(ws.name, rows))
        return sections
    except Exception:
        return []
