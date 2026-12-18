"""值班排班系统 · FastAPI 后端

启动：python backend/app.py  （或 uvicorn app:app --host 0.0.0.0 --port 8787，在 backend 目录下）
"""
import json
import os
import random
import secrets
import tempfile
from datetime import datetime
from pathlib import Path

from fastapi import Body, FastAPI, File, Header, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

import exporter
import parser as kebiao
import scheduler

ROOT = Path(__file__).resolve().parent.parent
# DUTY_DATA_DIR 可把数据目录指到项目之外（备份/回退时整目录 rsync，互不影响）
DATA = Path(os.environ.get("DUTY_DATA_DIR") or (ROOT / "data"))
DIST = ROOT / "frontend" / "dist"
DATA.mkdir(parents=True, exist_ok=True)

DEFAULT_SETTINGS = {
    "semester": "2026-2027-1",
    "days": [0, 1, 2, 3, 4],
    "dayLabels": ["星期一", "星期二", "星期三", "星期四", "星期五"],
    "slots": [
        {"id": "1-2", "label": "1-2节", "start": "08:00", "end": "09:30", "periods": [1, 2], "enabled": True},
        {"id": "3-5", "label": "3-5节", "start": "09:50", "end": "12:00", "periods": [3, 5], "enabled": True},
        {"id": "6-7", "label": "6-7节", "start": "14:00", "end": "15:25", "periods": [6, 7], "enabled": True},
        {"id": "8-9", "label": "8-9节", "start": "15:45", "end": "17:10", "periods": [8, 9], "enabled": True},
        {"id": "10-12", "label": "10-12节", "start": "19:00", "end": "21:10", "periods": [10, 12], "enabled": False},
    ],
    "depts": [
        {"id": "运营部", "name": "运营部"},
        {"id": "摄影部", "name": "摄影部"},
        {"id": "新闻部", "name": "新闻部"},
        {"id": "视频部", "name": "视频部"},
    ],
    "perGroup": 0,
    "targetPerWeek": 2,
    "targetLead": 1,
    "targetGrade2": 2,
    "targetJunior": 2,
    "gradeMix": {
        "enabled": True,
        "leadGrade": [24],
        "grade2": [25],
        "junior": [26],
        "weight": 1,
        "minSeniors": 1,
        "minJuniors": 1,
        "minLeads": 0,
        "allSlots": False,
        "maxPerWeek": 4,
    },
    "pairs": [],
    "title": "教博值班表",
}

app = FastAPI(title="值班排班系统")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------- 存储
def _path(name):
    return DATA / f"{name}.json"


def load(name, default):
    p = _path(name)
    if p.exists():
        try:
            return json.loads(p.read_text("utf-8"))
        except Exception:  # noqa: BLE001
            return default
    return default


def save(name, value):
    tmp = _path(name).with_suffix(".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(_path(name))


def _migrate(s):
    """旧版设置 → 新版字段（幂等）。旧版只有 gradeMix.enabled/senior/junior/weight。"""
    gm = s.get("gradeMix") or {}
    if "leadGrade" not in gm:
        gm["leadGrade"] = [24]
    if "grade2" not in gm:
        gm["grade2"] = [25]
    if "junior" not in gm:
        gm["junior"] = [26]
    gm.update({
        "enabled": gm.get("enabled", True),
        "weight": gm.get("weight", 1),
        "minSeniors": gm.get("minSeniors", 1),
        "minJuniors": gm.get("minJuniors", 1),
        "minLeads": gm.get("minLeads", 0),
        "allSlots": gm.get("allSlots", False),
        "maxPerWeek": gm.get("maxPerWeek", 4),
    })
    gm.pop("senior", None)
    s["gradeMix"] = gm
    s.setdefault("targetLead", 1)      # 大三 ≤1 班/周
    s.setdefault("targetGrade2", 2)    # 大二 ≤2 班/周
    s.setdefault("targetJunior", 2)    # 大一 ≤2 班/周
    s.setdefault("pairs", [])
    s.setdefault("title", "教博值班表")
    return s


def settings():
    s = load("settings", None)
    if not s:
        s = json.loads(json.dumps(DEFAULT_SETTINGS))
        save("settings", s)
        return s
    before = json.dumps(s, ensure_ascii=False, sort_keys=True)
    s = _migrate(s)
    if json.dumps(s, ensure_ascii=False, sort_keys=True) != before:
        save("settings", s)
    return s


def members():
    return load("members", {})


def plans():
    return load("plans", [])


def auth():
    a = load("auth", None)
    if not a:
        password = os.getenv('DUTY_ADMIN_PASSWORD')
        if not password:
            raise HTTPException(503, '首次启动请设置 DUTY_ADMIN_PASSWORD')
        a = {"password": password, "token": secrets.token_hex(16)}
        save("auth", a)
    return a


def require_admin(x_admin_token: str = Header(default="")):
    a = auth()
    if not x_admin_token or x_admin_token != a["token"]:
        raise HTTPException(status_code=401, detail="需要管理员登录")
    return True


def now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


# ---------------------------------------------------------------- 公共
@app.get("/api/health")
def health():
    return {"ok": True, "time": now()}


@app.get("/api/bootstrap")
def bootstrap():
    s = settings()
    return {
        "semester": s["semester"],
        "title": s.get("title", ""),
        "days": s["days"],
        "dayLabels": s["dayLabels"],
        "slots": s["slots"],
        "depts": s["depts"],
        "memberCount": len(members()),
    }


@app.post("/api/schedule/parse")
async def parse_schedule(file: UploadFile = File(...)):
    if not file.filename:
        raise HTTPException(400, "没有收到文件")
    suffix = Path(file.filename).suffix.lower()
    if suffix not in (".xls", ".xlsx", ".xlsm"):
        raise HTTPException(400, "只支持教务系统导出的 .xls / .xlsx 文件")
    raw = await file.read()
    if len(raw) > 5 * 1024 * 1024:
        raise HTTPException(400, "文件太大了")
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as f:
        f.write(raw)
        tmp = f.name
    try:
        s = settings()
        result = kebiao.parse_schedule(tmp, file.filename, s["slots"])
    finally:
        os.unlink(tmp)
    if result.get("ok") and result.get("sid"):
        m = members().get(result["sid"])
        if m:
            result["registered"] = {"name": m.get("name"), "dept": m.get("dept"), "grade": m.get("grade")}
    return result


@app.post("/api/schedule/submit")
def submit_schedule(payload: dict = Body(...)):
    sid = str(payload.get("sid") or "").strip()
    name = str(payload.get("name") or "").strip()
    if not sid or not name:
        raise HTTPException(400, "学号和姓名不能为空")
    busy = payload.get("busy") or []
    db = members()
    old = db.get(sid, {})
    s = settings()
    dept_in = str(payload.get("dept") or "").strip()
    valid_depts = {d["id"] for d in s["depts"]}
    m = {
        "sid": sid,
        "name": name,
        "grade": payload.get("grade") or old.get("grade"),
        "className": payload.get("className") or old.get("className", ""),
        "major": payload.get("major") or old.get("major", ""),
        "college": payload.get("college") or old.get("college", ""),
        "dept": dept_in if dept_in in valid_depts else old.get("dept", ""),
        "role": old.get("role", "member"),
        "priority": old.get("priority", "normal"),
        "note": old.get("note", ""),
        "busy": busy,
        "uploaded": True,
        "semester": payload.get("semester") or settings()["semester"],
        "updatedAt": now(),
    }
    db[sid] = m
    save("members", db)
    return {"ok": True, "member": m}


# ---------------------------------------------------------------- 管理员
@app.post("/api/admin/login")
def login(payload: dict = Body(...)):
    if str(payload.get("password", "")) != auth()["password"]:
        raise HTTPException(401, "密码不正确")
    return {"token": auth()["token"]}


@app.get("/api/admin/state")
def admin_state(token: str = Header(default="", alias="x-admin-token")):
    require_admin(token)
    return _state()


def _state():
    db = members()
    ms = list(db.values())
    ms.sort(key=lambda m: (m.get("dept") or "zz", m.get("grade") or 0, m.get("name") or ""))
    s = settings()
    by_dept = {d["id"]: 0 for d in s["depts"]}
    by_grade = {}
    for m in ms:
        if m.get("dept") in by_dept:
            by_dept[m["dept"]] += 1
        g = m.get("grade")
        if g:
            by_grade[str(g)] = by_grade.get(str(g), 0) + 1
    return {
        "members": ms,
        "settings": s,
        "plans": plans(),
        "summary": {
            "total": len(ms),
            "uploaded": sum(1 for m in ms if m.get("uploaded")),
            "byDept": by_dept,
            "byGrade": by_grade,
        },
    }


@app.get("/api/admin/state2")
def admin_state2(token: str = Header(default="", alias="x-admin-token")):
    require_admin(token)
    return _state()


@app.post("/api/admin/member")
def upsert_member(payload: dict = Body(...), token: str = Header(default="", alias="x-admin-token")):
    require_admin(token)
    sid = str(payload.get("sid") or "").strip()
    if not sid:
        raise HTTPException(400, "学号不能为空")
    db = members()
    old = db.get(sid, {})
    m = {
        "sid": sid,
        "name": payload.get("name") or old.get("name", ""),
        "grade": payload.get("grade", old.get("grade")),
        "className": payload.get("className", old.get("className", "")),
        "major": payload.get("major", old.get("major", "")),
        "college": payload.get("college", old.get("college", "")),
        "dept": payload.get("dept", old.get("dept", "")),
        "role": payload.get("role", old.get("role", "member")),
        "priority": payload.get("priority", old.get("priority", "normal")),
        "note": payload.get("note", old.get("note", "")),
        "busy": old.get("busy", []) if "busy" not in payload else payload["busy"],
        "uploaded": old.get("uploaded", False) if "uploaded" not in payload else payload["uploaded"],
        "semester": old.get("semester") or settings()["semester"],
        "updatedAt": now(),
    }
    db[sid] = m
    save("members", db)
    return {"ok": True, "member": m}


@app.post("/api/admin/member/delete")
def delete_member(payload: dict = Body(...), token: str = Header(default="", alias="x-admin-token")):
    require_admin(token)
    sid = str(payload.get("sid") or "")
    db = members()
    db.pop(sid, None)
    save("members", db)
    return {"ok": True}


@app.post("/api/admin/settings")
def update_settings(payload: dict = Body(...), token: str = Header(default="", alias="x-admin-token")):
    require_admin(token)
    s = settings()
    for k in ("semester", "perGroup", "targetPerWeek", "targetLead", "targetGrade2",
              "targetJunior", "gradeMix", "pairs", "title"):
        if k in payload:
            s[k] = payload[k]
    if "slots" in payload:
        s["slots"] = payload["slots"]
    save("settings", s)
    return {"ok": True, "settings": s}


@app.post("/api/admin/generate")
def generate(payload: dict = Body(default={}), token: str = Header(default="", alias="x-admin-token")):
    require_admin(token)
    s = settings()
    cfg = {
        "days": s["days"],
        "slots": s["slots"],
        "depts": s["depts"],
        "perGroup": s.get("perGroup", 0),
        "targetPerWeek": s["targetPerWeek"],
        "targetLead": s.get("targetLead", 1),
        "targetGrade2": s.get("targetGrade2", 2),
        "targetJunior": s.get("targetJunior", 2),
        "gradeMix": s["gradeMix"],
        "pairs": s.get("pairs", []),
        "locked": payload.get("locked") or {},
        "iterations": int(payload.get("iterations", 4000)),
    }
    seed = int(payload.get("seed") or random.randint(1, 10 ** 6))
    try:
        result = scheduler.generate(list(members().values()), cfg, seed=seed)
    except scheduler.ScheduleError as exc:
        raise HTTPException(422, detail=str(exc)) from exc
    result["seed"] = seed
    result["locked"] = payload.get("locked") or {}
    result["createdAt"] = now()
    return result


@app.post("/api/admin/plans")
def save_plan(payload: dict = Body(...), token: str = Header(default="", alias="x-admin-token")):
    require_admin(token)
    db = plans()
    pid = payload.get("id") or f"plan_{int(datetime.now().timestamp())}"
    plan = {
        "id": pid,
        "name": payload.get("name") or f"方案 {len(db) + 1}",
        "createdAt": now(),
        "assignments": payload.get("assignments", {}),
        "locked": payload.get("locked", {}),
        "stats": payload.get("stats", []),
        "violations": payload.get("violations", []),
        "score": payload.get("score"),
    }
    db = [p for p in db if p["id"] != pid]
    db.insert(0, plan)
    save("plans", db)
    return {"ok": True, "plan": plan}


@app.post("/api/admin/plans/delete")
def delete_plan(payload: dict = Body(...), token: str = Header(default="", alias="x-admin-token")):
    require_admin(token)
    pid = payload.get("id")
    save("plans", [p for p in plans() if p["id"] != pid])
    return {"ok": True}


@app.get("/api/admin/plan/{pid}/xlsx")
def export_xlsx(pid: str, token: str = Header(default="", alias="x-admin-token")):
    require_admin(token)
    plan = next((p for p in plans() if p["id"] == pid), None)
    if not plan:
        raise HTTPException(404, "方案不存在")
    s = settings()
    out = DATA / f"值班表_{exporter.stamp()}.xlsx"
    exporter.save_xlsx(str(out), plan, s)
    return FileResponse(
        str(out),
        filename=f"{s.get('title', '值班表')}_{plan.get('name', '')}.xlsx".replace(" ", ""),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


@app.get("/api/admin/plan/{pid}/png")
def export_png(pid: str, token: str = Header(default="", alias="x-admin-token")):
    require_admin(token)
    plan = next((p for p in plans() if p["id"] == pid), None)
    if not plan:
        raise HTTPException(404, "方案不存在")
    s = settings()
    out = DATA / f"值班表_{exporter.stamp()}.png"
    exporter.save_png(str(out), plan, s)
    return FileResponse(str(out), filename=f"{s.get('title', '值班表')}_{plan.get('name', '')}.png".replace(" ", ""), media_type="image/png")


@app.get("/api/admin/export/json")
def export_json(token: str = Header(default="", alias="x-admin-token")):
    require_admin(token)
    payload = {"exportedAt": now(), "settings": settings(), "members": list(members().values()), "plans": plans()}
    out = DATA / f"备份_{exporter.stamp()}.json"
    exporter.save_json(str(out), payload)
    return FileResponse(str(out), filename=out.name, media_type="application/json")


@app.post("/api/admin/password")
def change_password(payload: dict = Body(...), token: str = Header(default="", alias="x-admin-token")):
    require_admin(token)
    new = str(payload.get("password") or "").strip()
    if len(new) < 6:
        raise HTTPException(400, "密码至少 6 位")
    a = auth()
    a["password"] = new
    save("auth", a)
    return {"ok": True}


# ---------------------------------------------------------------- 演示数据
SURNAMES = "王李张刘陈杨赵黄周吴徐孙胡朱高林何郭马罗梁宋郑谢韩唐冯于董萧程曹袁邓许傅沈曾彭吕苏卢蒋蔡贾丁魏薛叶阎余潘杜戴夏钟汪田任姜范方石姚谭廖邹熊金陆郝孔白崔康毛邱秦江史顾侯邵孟龙万段雷钱汤尹黎易常武乔贺赖龚文"
GIVEN = "子涵雨欣佳怡思远晨曦梦琪雨桐一诺浩然若曦婧怡嘉怡欣怡梓涵俊杰雨泽志强文博雅静晓东嘉豪思雨欣悦"


def _mock_name(rng):
    return rng.choice(SURNAMES) + rng.choice(GIVEN) + (rng.choice(GIVEN) if rng.random() < 0.5 else "")


@app.post("/api/admin/mock")
def mock(payload: dict = Body(default={}), token: str = Header(default="", alias="x-admin-token")):
    require_admin(token)
    rng = random.Random(20260101)
    s = settings()
    slots = [x["id"] for x in s["slots"] if x.get("enabled", True)]
    days = s["days"]
    count = int(payload.get("count", 96))
    replace = bool(payload.get("replace", True))
    db = {} if replace else members()
    dept_ids = [d["id"] for d in s["depts"]]
    grades = [int(x) for x in (payload.get("grades") or [24, 25, 26])]
    weights = [0.25, 0.3, 0.45][: len(grades)]
    for i in range(count):
        grade = rng.choices(grades, weights=weights[: len(grades)])[0]
        sid = f"20{grade:02d}{rng.randint(100000, 999999)}"
        busy = []
        for d in days:
            for sl in slots:
                if rng.random() < 0.42:
                    busy.append(f"{d}|{sl}")
        if len(busy) > len(days) * len(slots) - 5:
            busy = busy[: len(days) * len(slots) - 5]
        db[sid] = {
            "sid": sid,
            "name": _mock_name(rng),
            "grade": grade,
            "className": f"{grade}软工{rng.randint(1, 3)}班",
            "major": "软件工程",
            "college": "网络空间安全学院",
            "dept": dept_ids[i % len(dept_ids)],
            "role": "member",
            "priority": "normal",
            "note": "",
            "busy": busy,
            "uploaded": True,
            "semester": s["semester"],
            "updatedAt": now(),
        }
    save("members", db)
    return {"ok": True, "count": len(db)}


@app.post("/api/admin/reset")
def reset(payload: dict = Body(default={}), token: str = Header(default="", alias="x-admin-token")):
    require_admin(token)
    what = payload.get("what", "members")
    if what in ("members", "all"):
        save("members", {})
    if what in ("plans", "all"):
        save("plans", [])
    if what == "all":
        save("settings", json.loads(json.dumps(DEFAULT_SETTINGS)))
    return {"ok": True}


# ---------------------------------------------------------------- 前端静态文件
if (DIST / "index.html").exists():
    if (DIST / "assets").exists():
        app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")

    @app.get("/{full_path:path}")
    def spa(full_path: str):
        if full_path.startswith("api/"):
            raise HTTPException(404, "not found")
        candidate = DIST / full_path
        if full_path and candidate.is_file():
            return FileResponse(candidate)
        return FileResponse(DIST / "index.html")


if __name__ == "__main__":
    import uvicorn

    try:
        port = int(os.environ.get("PORT") or 8787)
    except ValueError:
        port = 8787
    if not load('auth', None) and not os.getenv('DUTY_ADMIN_PASSWORD'):
        from getpass import getpass
        password = getpass('首次启动，请设置管理员密码（至少 12 位）：')
        if len(password) < 12:
            raise SystemExit('密码过短，请重新启动。')
        os.environ['DUTY_ADMIN_PASSWORD'] = password
    auth()
    print(f"值班排班系统 http://127.0.0.1:{port}")
    uvicorn.run(app, host=os.getenv('DUTY_HOST', '127.0.0.1'), port=port, log_level='info')
