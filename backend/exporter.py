"""导出：值班表 Excel / JSON 备份"""
import json
from datetime import datetime

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

BROWN = "5B3A22"
CREAM = "FBF7EC"
GOLD = "C9A45C"

THIN = Side(style="thin", color="C9BBA6")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)

# 名单里出现的同名学生（例如两个"李静"），导出时带上年级/班级尾注加以区分，
# 避免表格上两个一模一样的名字让人分不清谁是谁。
_DURATION_RE = None


def _dup_names(assignments=None):
    """返回 {名字: True}——整个方案里出现两次以上的人名。"""
    seen = {}
    for k, v in (assignments or {}).items():
        for p in v:
            seen.setdefault(p.get("name", ""), set()).add(p.get("sid", ""))
    return {n for n, sids in seen.items() if n and len(sids) > 1}


def _tag_of(entry):
    """同名人的区分尾注：用 26级/25级（比"2班"这种更不容易被看成一个字）。"""
    g = (entry or {}).get("grade")
    if g:
        return f"{g}级"
    cls = (entry or {}).get("className") or ""
    if cls:
        import re

        m = re.search(r"(\d+)班", cls)
        if m:
            return m.group(1) + "班"
    return ""


def _cell_text(entry, depts, dups=None):
    lines = []
    for d in depts:
        people = entry["assignments"].get(f"{entry['day']}|{entry['slot']}|{d['id']}", [])
        names = []
        for p in people:
            nm = p["name"]
            if dups and nm in dups:
                tg = _tag_of(p)
                if tg:
                    nm = f"{nm}（{tg}）"
            names.append(nm)
        if names:
            lines.append(f"{d['name']}：" + " ".join(names))
    return "\n".join(lines)


def build_workbook(plan, settings):
    wb = Workbook()
    ws = wb.active
    ws.title = "值班表"
    _dups = _dup_names(plan.get("assignments", {}))

    days = settings["dayLabels"]
    slots = [s for s in settings["slots"] if s.get("enabled", True)]
    depts = settings["depts"]
    ncol = 1 + len(days)

    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=ncol)
    title = ws.cell(row=1, column=1, value=f"{settings.get('title') or '教博值班表'}　{settings.get('semester', '')}")
    title.font = Font(name="宋体", size=16, bold=True, color=BROWN)
    title.alignment = Alignment(horizontal="center", vertical="center")
    ws.row_dimensions[1].height = 34

    header = ws.cell(row=2, column=1, value="节次")
    header.font = Font(name="宋体", size=11, bold=True, color="FFFFFF")
    header.fill = PatternFill("solid", fgColor=BROWN)
    header.alignment = Alignment(horizontal="center", vertical="center")
    header.border = BORDER

    for i, day in enumerate(days, start=2):
        c = ws.cell(row=2, column=i, value=day)
        c.font = Font(name="宋体", size=11, bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor=BROWN)
        c.alignment = Alignment(horizontal="center", vertical="center")
        c.border = BORDER
    ws.row_dimensions[2].height = 26

    for si, slot in enumerate(slots):
        r = 3 + si
        label = f"{slot['label']}\n{slot.get('start', '')}-{slot.get('end', '')}".strip()
        c = ws.cell(row=r, column=1, value=label)
        c.font = Font(name="宋体", size=11, bold=True, color=BROWN)
        c.fill = PatternFill("solid", fgColor=CREAM)
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        c.border = BORDER
        ws.row_dimensions[r].height = 108
        for di, _day_label in enumerate(days):
            text = _cell_text({"assignments": plan["assignments"], "day": di, "slot": slot["id"]},
                              depts, _dups)
            cell = ws.cell(row=r, column=2 + di, value=text)
            cell.font = Font(name="宋体", size=10)
            cell.alignment = Alignment(horizontal="left", vertical="top", wrap_text=True)
            cell.border = BORDER

    ws.column_dimensions["A"].width = 12
    for i in range(len(days)):
        ws.column_dimensions[get_column_letter(2 + i)].width = 34
    ws.freeze_panes = "B3"

    # 统计
    ws2 = wb.create_sheet("统计")
    headers = ["姓名", "学号", "年级", "部门", "本周班次"]
    for i, h in enumerate(headers, start=1):
        c = ws2.cell(row=1, column=i, value=h)
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor=BROWN)
        c.alignment = Alignment(horizontal="center")
    for ri, st in enumerate(plan.get("stats", []), start=2):
        ws2.cell(row=ri, column=1, value=st["name"])
        ws2.cell(row=ri, column=2, value=st["sid"])
        ws2.cell(row=ri, column=3, value=f"{st['grade']}级" if st.get("grade") else "")
        ws2.cell(row=ri, column=4, value=st.get("dept", ""))
        ws2.cell(row=ri, column=5, value=st.get("count", 0))
    widths = [12, 16, 8, 10, 10]
    for i, w in enumerate(widths, start=1):
        ws2.column_dimensions[get_column_letter(i)].width = w

    return wb


def save_xlsx(path, plan, settings):
    wb = build_workbook(plan, settings)
    wb.save(path)


def save_json(path, payload):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)


def stamp():
    return datetime.now().strftime("%Y%m%d_%H%M")


# ---------------------------------------------------------------- PNG
# 按平台依次尝试：Windows 黑体 → 思源黑体 → 等线 → 微软雅黑 → Linux Noto CJK / 文泉驿。
# 黑体排在最前：小字号下人名的笔画分得开，不会糊成一团被看成"别的字"。
FONT_CANDIDATES = [
    (r"C:\Windows\Fonts\simhei.ttf", r"C:\Windows\Fonts\simhei.ttf"),
    (r"C:\Windows\Fonts\SourceHanSansSC-Regular.otf", r"C:\Windows\Fonts\SourceHanSansSC-Bold.otf"),
    (r"C:\Windows\Fonts\NotoSansSC-Regular.ttf", r"C:\Windows\Fonts\NotoSansSC-Bold.ttf"),
    (r"C:\Windows\Fonts\Deng.ttf", r"C:\Windows\Fonts\Dengb.ttf"),
    (r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\msyhbd.ttc"),
    ("/usr/share/fonts/google-noto-cjk/NotoSansCJK-Regular.ttc",
     "/usr/share/fonts/google-noto-cjk/NotoSansCJK-Bold.ttc"),
    ("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
     "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"),
    ("/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
     "/usr/share/fonts/truetype/noto/NotoSansCJK-Bold.ttc"),
    ("/usr/share/fonts/wqy-microhei/wqy-microhei.ttc", "/usr/share/fonts/wqy-microhei/wqy-microhei.ttc"),
    ("/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc", "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc"),
]

# 导出时真正要用到的全部字符（人名 + 部门名 + 标题），用于校验字体覆盖
_PROBE = set()

_FONT_CACHE = {}


def register_text(*texts):
    """登记导出会出现的文字，选字体时用来确认"这些字真的画得出来"。"""
    for t in texts:
        if t:
            _PROBE.update(ch for ch in str(t) if not ch.isspace())
    _FONT_CACHE.clear()


def _glyphs_ok(path, chars):
    """字体能不能画出这些字。

    优先用 fontTools 读 cmap（快、准）；服务器上没有装 fontTools 时，
    退回"真渲染一遍，看是不是豆腐块"的笨办法，绝不因为缺个可选依赖就整张图崩掉。
    """
    try:
        from fontTools.ttLib import TTFont, TTCollection
    except Exception:  # noqa: BLE001
        return _glyphs_render_ok(path, chars)
    try:
        if path.lower().endswith(".ttc"):
            font = TTCollection(path, fontNumber=0).fonts[0]
        else:
            font = TTFont(path, fontNumber=0)
        cmap = font.getBestCmap() or {}
    except Exception:  # noqa: BLE001
        return True                      # 读不出来就别拦着该字体
    missing = [c for c in chars if ord(c) not in cmap]
    return not missing


def _glyphs_render_ok(path, chars):
    """没有 fontTools 时的兜底：把字画出来看"墨迹"是否和对照字符一个样。

    汉字笔画密度差别很大，只数黑像素会误判；这里比较：
      · 全是 0 像素 / 几乎全满 → 没字形（豆腐块）
      · 和"字体肯定没有的字"（私用区 U+E000）画出来一模一样 → 也是豆腐块
    """
    from PIL import Image, ImageDraw, ImageFont

    try:
        fnt = ImageFont.truetype(path, 40)
    except Exception:  # noqa: BLE001
        return False

    def ink(ch):
        box = Image.new("L", (56, 56), 0)
        d = ImageDraw.Draw(box)
        d.text((4, 0), ch, font=fnt, fill=255)
        data = list(box.getdata())
        dark = sum(1 for px in data if px > 32)
        return dark, tuple(sorted(data))

    ref_glyph = "\ue000"
    ref_dark, ref_sig = ink(ref_glyph)
    if ref_dark == 0:
        # 这个字体连私用区都画不出来（或画不出任何东西），没法做对照，直接放行
        return True
    for ch in chars:
        dark, sig = ink(ch)
        if dark == 0 or dark > 56 * 56 * 0.92:
            return False
        if sig == ref_sig:
            return False
    return True


def _fonts():
    """返回 (常规体, 粗体)；选过一次就缓存，避免每画一个字都去解析字体表。"""
    from PIL import ImageFont

    probe = "".join(sorted(_PROBE))
    if probe in _FONT_CACHE:
        return _FONT_CACHE[probe]
    first_ok = (None, None)
    for reg, bold in FONT_CANDIDATES:
        try:
            ImageFont.truetype(reg, 20)
        except Exception:  # noqa: BLE001
            continue
        if first_ok[0] is None:
            first_ok = (reg, reg)          # 兜底：全都覆盖不全时也有字体用
        if probe and not _glyphs_ok(reg, probe):
            continue
        try:
            ImageFont.truetype(bold, 20)
        except Exception:  # noqa: BLE001
            bold = reg  # 没有粗体就用常规体代替，别整体退化到默认字体
        _FONT_CACHE[probe] = (reg, bold)
        return reg, bold
    _FONT_CACHE[probe] = first_ok
    return first_ok


def font_report():
    """给自检工具用：返回 (是否可用, 说明)。"""
    reg, bold = _fonts()
    if not reg:
        try:
            from PIL import ImageFont

            ImageFont.load_default()
        except Exception:  # noqa: BLE001
            return False, "Pillow 默认字体不可用"
        return False, "未找到中文字体（导出图片会乱码），请安装 Noto Sans CJK 或微软雅黑"
    return True, f"{reg}（粗体 {bold}）"


def _font(size, bold=False):
    from PIL import ImageFont

    reg, bd = _fonts()
    path = (bd or reg) if bold else reg
    try:
        return ImageFont.truetype(path, size)
    except Exception:  # noqa: BLE001
        return ImageFont.load_default()


def _wrap(text, font, max_w, draw):
    """按像素宽度折行：中文逐字断，英文/数字整词不拆。"""
    try:
        import re

        tokens = re.findall(r"[A-Za-z0-9_.·\-]+|.", text)
    except Exception:  # noqa: BLE001
        tokens = list(text)
    lines, cur = [], ""
    for tk in tokens:
        trial = cur + tk
        if draw.textlength(trial, font=font) <= max_w or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = tk
    if cur:
        lines.append(cur)
    return lines


def _fit(draw, text, font, max_w, floor=13):
    """单行文字太长就缩字号，直到放得下（最短 floor px）。"""
    from PIL import ImageFont

    size = getattr(font, "size", 20)
    while size > floor and draw.textlength(text, font=font) > max_w:
        size -= 1
        try:
            font = ImageFont.truetype(font.path, size)
        except Exception:  # noqa: BLE001
            break
    return font


def save_png(path, plan, settings):
    """把值班表渲染成一张适合发微信群的图片。"""
    from PIL import Image, ImageDraw

    days = settings["dayLabels"]
    slots = [s for s in settings["slots"] if s.get("enabled", True)]
    depts = settings["depts"]
    assignments = plan.get("assignments", {})

    # 先把这次导出会出现的所有字登记给字体选择器，确保选出的字体画得出每个名字
    register_text(settings.get("title") or "教博值班表", settings.get("semester", ""),
                  *[d["name"] for d in depts], *days,
                  *[s.get("label", "") + s.get("start", "") + s.get("end", "") for s in slots],
                  *[p.get("name", "") for k in assignments for p in assignments.get(k, [])])
    _dups = _dup_names(assignments)

    width = 1720
    pad = 40
    label_w = 140
    cell_w = (width - pad * 2 - label_w) // max(len(days), 1)

    f_title = _font(46, True)
    f_sub = _font(24)
    f_head = _font(28, True)
    f_slot = _font(24, True)
    f_time = _font(18)
    f_dept = _font(19, True)
    f_name = _font(21)
    f_foot = _font(18)

    tmp = Image.new("RGB", (width, 10), "white")
    mdraw = ImageDraw.Draw(tmp)

    # 左栏：部门名（定宽，超出缩字号）；右栏：人名（尽量塞进一行，实在塞不下才整块折行）
    dept_max = 0
    for d in depts:
        dept_max = max(dept_max, mdraw.textlength(d["name"], font=f_dept))
    dept_col = int(min(max(dept_max, 60), 104))
    name_x = 12 + dept_col + 8
    name_w = cell_w - name_x - 2

    def _name_lines(people):
        """名字绝不拆行，但也不挤成一坨：一行放得下几个就放几个。
        能整行放两个三个就放，实在塞不下就少放一个换行，必要时才逐级缩字号（最小 17px）。"""
        out = []
        label = {}
        for p in people:
            nm = p["name"]
            if nm in _dups:
                tg = _tag_of(p)
                nm = f"{nm}（{tg}）" if tg else nm
            label[id(p)] = nm
        seq = [label[id(p)] for p in people]
        i = 0
        while i < len(seq):
            placed = 0
            for take in (3, 2, 1):
                if i + take > len(seq):
                    continue
                chunk = "　".join(seq[i:i + take])
                fnt = _fit(mdraw, chunk, f_name, name_w)
                if mdraw.textlength(chunk, font=fnt) <= name_w:
                    placed = take
                    out.append((chunk, fnt))
                    break
            if not placed:      # 单人名字都放不下：整块缩到能放为止
                chunk = seq[i]
                fnt = _fit(mdraw, chunk, f_name, name_w, floor=15)
                out.append((chunk, fnt))
                placed = 1
            i += placed
        return out

    rows = []
    for slot in slots:
        cells = []
        for di in range(len(days)):
            blocks = []
            for d in depts:
                people = assignments.get(f"{di}|{slot['id']}|{d['id']}", [])
                if not people:
                    continue
                blocks.append((d["name"], _name_lines(people)))
            cells.append(blocks)
        rows.append((slot, cells))

    head_h = 74
    row_h = 60
    for _slot, cells in rows:
        for blocks in cells:
            if not blocks:
                row_h = max(row_h, 112)
                continue
            need = 26 + sum(len(b[1]) * 34 + 8 for b in blocks)
            row_h = max(row_h, need)
    row_h = min(row_h, 460)
    title_h = 176
    foot_h = 92
    height = title_h + head_h + row_h * len(rows) + foot_h

    img = Image.new("RGB", (width, height), "#FBF7EC")
    draw = ImageDraw.Draw(img)

    # 顶部标题区
    draw.rectangle([0, 0, width, title_h], fill="#5B3A22")
    draw.rectangle([0, title_h - 8, width, title_h], fill="#C9A45C")
    title = settings.get("title") or "教博值班表"
    tw = draw.textlength(title, font=f_title)
    draw.text(((width - tw) / 2, 44), title, font=f_title, fill="#FFFFFF")
    _people = len({p['sid'] for k in assignments for p in assignments[k]})
    _shifts = sum(len(assignments[k]) for k in assignments)
    sub = f"{settings.get('semester', '')}　{_people} 人值班 · 共 {_shifts} 人次　生成于 {stamp()}"
    sw = draw.textlength(sub, font=f_sub)
    draw.text(((width - sw) / 2, 112), sub, font=f_sub, fill="#E8D5A9")

    # 表头
    y = title_h
    draw.rectangle([pad, y, pad + label_w, y + head_h], fill="#6B4527")
    draw.text((pad + 26, y + 22), "节次", font=f_head, fill="#FFFFFF")
    for i, day in enumerate(days):
        x = pad + label_w + i * cell_w
        draw.rectangle([x, y, x + cell_w, y + head_h], fill="#6B4527", outline="#FBF7EC", width=2)
        dw = draw.textlength(day, font=f_head)
        draw.text((x + (cell_w - dw) / 2, y + 22), day, font=f_head, fill="#FFFFFF")
    y += head_h

    for slot, cells in rows:
        h = row_h
        draw.rectangle([pad, y, pad + label_w, y + h], fill="#F3EAD8", outline="#D8C6A6", width=2)
        sl = slot.get("label", slot["id"])
        sw2 = draw.textlength(sl, font=f_slot)
        draw.text((pad + (label_w - sw2) / 2, y + 20), sl, font=f_slot, fill="#5B3A22")
        tm = f"{slot.get('start', '')}-{slot.get('end', '')}".strip("-")
        if tm:
            tw2 = draw.textlength(tm, font=f_time)
            draw.text((pad + (label_w - tw2) / 2, y + 52), tm, font=f_time, fill="#8A7355")

        for i, blocks in enumerate(cells):
            x = pad + label_w + i * cell_w
            draw.rectangle([x, y, x + cell_w, y + h], fill="#FFFFFF", outline="#D8C6A6", width=2)
            yy = y + 22
            if not blocks:
                draw.text((x + 20, yy), "—", font=f_name, fill="#CBBBA4")
            for dname, lines in blocks:
                df = _fit(draw, dname, f_dept, dept_col)
                draw.text((x + 12, yy + 4), dname, font=df, fill="#A8813C")
                for li, (line, fnt) in enumerate(lines):
                    draw.text((x + name_x, yy + li * 34), line, font=fnt, fill="#2B2B2B")
                yy += len(lines) * 34 + 8
        y += h

    # 页脚
    draw.rectangle([pad, y + 20, pad + 4, y + 44], fill="#C9A45C")
    draw.text((pad + 18, y + 22), "值班要求：提前 5 分钟到岗，做好交接记录；临时调班请提前一天在群里说明。", font=f_foot, fill="#6B5638")
    right = "中国教师博物馆 · 曲阜师范大学"
    rw = draw.textlength(right, font=f_foot)
    draw.text((width - pad - rw, y + 22), right, font=f_foot, fill="#A08A66")

    img.save(path, "PNG")
    return path
