"""教务系统个人课表解析：.xls / .xlsx -> 忙闲网格

适配"学生个人课表_学号.xls"这类导出：
  第1行  曲阜师范大学 张三 学生个人课表
  第2行  学年学期：2026-2027-1  班级：24软工2班  专业：软件工程  学院：网络空间安全学院
  第3行  空 | 星期一 ... 星期日
  第4行起  第1~2节 08:00-09:30 | 课程...（一格可多门课）
"""
import os
import re

DAY_CHARS = "一二三四五六日"
DAY_RE = re.compile(r"星期\s*([一二三四五六日天])")
ROW_RANGE_RE = re.compile(r"第?\s*(\d{1,2})\s*[~～\-–—至到]\s*(\d{1,2})\s*节")
CELL_PERIODS_RE = re.compile(r"\[(\d{1,2}(?:\s*-\s*\d{1,2})*)\]\s*节")
NAME_RE = re.compile(r"(?:大学|学院)\s*([\u4e00-\u9fa5]{2,4})\s*学生个人课表")
SID_IN_TEXT_RE = re.compile(r"(?:学号|学籍号)\s*[:：]?\s*(\d{6,14})")
SID_FILE_RE = re.compile(r"(\d{8,14})")

META_KEYS = {
    "semester": r"学年学期\s*[:：]\s*([^\s]+)",
    "className": r"班级\s*[:：]\s*([^\s]+)",
    "major": r"专业\s*[:：]\s*([^\s]+)",
    "college": r"学院\s*[:：]\s*([^\s]+)",
}


def _read_xls(path):
    import xlrd
    book = xlrd.open_workbook(path)
    sheets = []
    for sh in book.sheets():
        rows = []
        for r in range(sh.nrows):
            rows.append([str(sh.cell_value(r, c)).strip() for c in range(sh.ncols)])
        sheets.append(rows)
    return sheets


def _read_xlsx(path):
    from openpyxl import load_workbook
    wb = load_workbook(path, data_only=True, read_only=True)
    sheets = []
    for ws in wb.worksheets:
        rows = []
        for row in ws.iter_rows(values_only=True):
            rows.append(["" if v is None else str(v).strip() for v in row])
        sheets.append(rows)
    wb.close()
    return sheets


def read_sheets(path):
    with open(path, "rb") as f:
        head = f.read(4)
    if head == b"\xd0\xcf\x11\xe0":
        return _read_xls(path)
    try:
        return _read_xlsx(path)
    except Exception:
        return _read_xls(path)


def _day_columns(row):
    cols = {}
    for i, v in enumerate(row):
        m = DAY_RE.search(v or "")
        if m:
            ch = "日" if m.group(1) == "天" else m.group(1)
            if ch in DAY_CHARS:
                cols.setdefault(DAY_CHARS.index(ch), i)
    return cols


def _row_periods(row):
    """从行首单元格解析节次范围，例如 '第3~5节 09:50-12:00'"""
    for v in row[:3]:
        if not v:
            continue
        m = ROW_RANGE_RE.search(v)
        if m:
            a, b = int(m.group(1)), int(m.group(2))
            if 0 < a <= b <= 20:
                return a, b
    return None


def _cell_periods(text):
    """单元格里 [01-02-03]节 这样的真实节次，优先级高于行范围"""
    m = CELL_PERIODS_RE.search(text or "")
    if not m:
        return None
    try:
        nums = [int(x) for x in m.group(1).split("-") if x.strip()]
    except ValueError:
        return None
    if not nums or any(n <= 0 or n > 20 for n in nums):
        return None
    return min(nums), max(nums)


def parse_schedule(path, filename="", canonical_slots=None):
    """返回解析结果 dict；canonical_slots=[{id,label,periods:[a,b]},...]"""
    warnings = []
    try:
        sheets = read_sheets(path)
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": f"无法读取该文件：{exc}"}

    grid = None
    for rows in sheets:
        for i, row in enumerate(rows[:30]):
            if len(_day_columns(row)) >= 3:
                grid = (rows, i)
                break
        if grid:
            break
    if not grid:
        return {"ok": False, "error": "没有找到“星期一…星期日”表头，可能不是教务系统导出的课表"}

    rows, header_idx = grid
    day_cols = _day_columns(rows[header_idx])

    # 元信息
    head_text = " ".join(" ".join(r) for r in rows[:6])
    meta = {}
    for key, pat in META_KEYS.items():
        m = re.search(pat, head_text)
        meta[key] = m.group(1) if m else ""

    name = ""
    m = NAME_RE.search(head_text)
    if m:
        name = m.group(1)
    else:
        for r in rows[:4]:
            for v in r:
                if "学生个人课表" in v:
                    left = v.replace("学生个人课表", "").strip()
                    left = re.sub(r"^.*?(?:大学|学院)\s*", "", left)
                    if 2 <= len(left) <= 4:
                        name = left
                    break
            if name:
                break
        if not name:
            warnings.append("没识别到姓名，请确认表头是否含“XXX 学生个人课表”")

    sid = ""
    m = SID_FILE_RE.search(filename or "")
    if m:
        sid = m.group(1)
    else:
        m = SID_IN_TEXT_RE.search(head_text)
        sid = m.group(1) if m else ""
    if not sid:
        warnings.append("没识别到学号（建议文件名带学号，如 学生个人课表_2024000000.xls）")

    grade = None
    if len(sid) >= 4 and sid[:4].isdigit():
        y = int(sid[:4])
        if 2000 <= y <= 2100:
            grade = y % 100
    if grade is None:
        m = re.match(r"(\d{2})", meta.get("className", ""))
        if m:
            grade = int(m.group(1))

    # 逐行解析节次
    busy_periods = {}          # (day, period) -> 课程文本
    slot_rows = []             # (label, (a,b) or None, row_index)
    for r in range(header_idx + 1, len(rows)):
        row = rows[r]
        periods = _row_periods(row)
        if not periods:
            continue
        slot_rows.append((row[0] or row[1] or "", periods, r))

    if not slot_rows:
        return {"ok": False, "error": "找到表头但没有解析到节次行（第X~Y节），格式可能不同"}

    parsed_rows = []
    for label, periods, r in slot_rows:
        for day, col in day_cols.items():
            text = rows[r][col] if col < len(rows[r]) else ""
            text = (text or "").strip()
            if not text:
                continue
            real = _cell_periods(text) or periods
            for p in range(real[0], real[1] + 1):
                busy_periods[(day, p)] = text.split("\n")[0]
        parsed_rows.append({
            "label": str(label).replace("\n", " ").strip(),
            "periods": list(periods),
            "days": [bool((rows[r][c] if c < len(rows[r]) else "").strip()) for d, c in sorted(day_cols.items())],
        })

    # 映射到系统定义的时段（按节次重叠判断，跨节次的课算忙）
    slots = canonical_slots or []
    busy, preview = [], []
    for s in slots:
        a, b = s.get("periods") or [1, 1]
        cells = []
        for d in range(5):
            hit = any((d, p) in busy_periods for p in range(a, b + 1))
            if hit:
                busy.append(f"{d}|{s['id']}")
            cells.append({
                "day": d,
                "busy": hit,
                "text": next((busy_periods[(d, p)] for p in range(a, b + 1) if (d, p) in busy_periods), ""),
            })
        preview.append({"slot": s["id"], "label": s.get("label", s["id"]), "cells": cells})

    if len(day_cols) < 5:
        warnings.append("课表里只有不到 5 个工作日列，请确认")

    return {
        "ok": True,
        "name": name,
        "sid": sid,
        "grade": grade,
        **{k: meta.get(k, "") for k in META_KEYS},
        "busy": busy,
        "preview": preview,
        "warnings": warnings,
        "file": os.path.basename(filename or path),
    }
