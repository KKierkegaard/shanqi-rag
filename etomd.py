import os
import html
import openpyxl


def _normalize_text(value):
    if value is None:
        return ""
    return html.escape(str(value)).replace("\n", " ").strip()


def _trim_row(values):
    row = [_normalize_text(v) for v in values]
    while row and row[-1] == "":
        row.pop()
    return row


def _xlsx_rows(ws):
    rows = []
    for values in ws.iter_rows(values_only=True):
        row = _trim_row(values)
        rows.append(row)

    while rows and not any(rows[-1]):
        rows.pop()
    return rows


def _xls_rows(sheet):
    rows = []
    for i in range(sheet.nrows):
        row = _trim_row(sheet.row_values(i))
        rows.append(row)

    while rows and not any(rows[-1]):
        rows.pop()
    return rows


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


def excel_to_md(path, callback=None):
    ext = os.path.splitext(path)[1].lower()
    if ext not in (".xlsx", ".xls"):
        raise ValueError("只支持 .xlsx 和 .xls")

    out = [f"# {os.path.splitext(os.path.basename(path))[0]}\n"]

    if ext == ".xlsx":
        wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
        total = max(len(wb.sheetnames), 1)
        for idx, name in enumerate(wb.sheetnames, start=1):
            if callback:
                callback(max(idx - 0.5, 0.0), total, f"{name} [loading]")
            rows = _xlsx_rows(wb[name])
            out.append(_rows_to_text(name, rows))
            out.append("")
            if callback:
                callback(idx, total, f"{name} [converted]")
    else:
        import xlrd

        wb = xlrd.open_workbook(path, formatting_info=False)
        sheets = wb.sheets()
        total = max(len(sheets), 1)
        for idx, sheet in enumerate(sheets, start=1):
            if callback:
                callback(max(idx - 0.5, 0.0), total, f"{sheet.name} [loading]")
            rows = _xls_rows(sheet)
            out.append(_rows_to_text(sheet.name, rows))
            out.append("")
            if callback:
                callback(idx, total, f"{sheet.name} [converted]")

    md_path = os.path.splitext(path)[0] + ".md"
    with open(md_path, "w", encoding="utf-8") as f:
        f.write("\n".join(out))
    return md_path


if __name__ == "__main__":
    path = r"D:\test\demo.xlsx"
    print("输出文件：", excel_to_md(path))
