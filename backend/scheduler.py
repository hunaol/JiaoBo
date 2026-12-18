"""精确周班次与跨部门大节覆盖。仅在可行解之间优化偏好。"""
import random
from collections import Counter, defaultdict
from math import inf

from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import coo_matrix


class ScheduleError(ValueError):
    pass


class Model:
    def __init__(self):
        self.cost, self.upper, self.integer = [], [], []
        self.rows, self.cols, self.values = [], [], []
        self.lo, self.hi = [], []

    def var(self, cost, binary=False):
        self.cost.append(cost)
        self.upper.append(1 if binary else inf)
        self.integer.append(int(binary))
        return len(self.cost) - 1

    def limit(self, indices, lo=-inf, hi=inf, minus=()):
        for group, sign in ((indices, 1), (minus, -1)):
            for i in group:
                self.rows.append(len(self.lo))
                self.cols.append(i)
                self.values.append(sign)
        self.lo.append(lo)
        self.hi.append(hi)

    def solve(self):
        a = coo_matrix((self.values, (self.rows, self.cols)),
                       shape=(len(self.lo), len(self.cost))).tocsc()
        r = milp(self.cost, integrality=self.integer, bounds=Bounds(0, self.upper),
                 constraints=LinearConstraint(a, self.lo, self.hi),
                 options={'time_limit': 10})
        if r.status == 2:
            raise ScheduleError('大二、大三的空闲时段与剩余周次数不足以同时覆盖所有大节，请核对课表和锁定岗位。')
        if r.x is None or r.status not in (0, 1):
            raise ScheduleError('求解未完成，请重试。未返回未通过校验的班表。')
        return r.x, round(float(r.fun), 3)


def generate(members, cfg, seed=20260101):
    rng = random.Random(seed)
    depts = [d['id'] for d in cfg['depts']]
    times = {f"{d}|{s['id']}": (d, s['id']) for d in cfg['days']
             for s in cfg['slots'] if s.get('enabled', True)}
    if not times or not depts:
        raise ScheduleError('请先设置值班部门和启用的大节。')
    mix = cfg.get('gradeMix') or {}
    leads = set(map(int, mix.get('leadGrade') or [24]))
    second = set(map(int, mix.get('grade2') or [25]))
    juniors = set(map(int, mix.get('junior') or [26]))
    seniors = leads | second
    if leads & second or seniors & juniors:
        raise ScheduleError('年级配置重复，请检查大一、大二、大三的年级划分。')
    people, target = {}, {}
    for m in members:
        sid, name = m['sid'], m.get('name') or m['sid']
        if sid in people:
            raise ScheduleError(f'{name} 的学号重复。')
        try:
            grade = int(m.get('grade') or 0)
        except (ValueError, TypeError):
            grade = 0
        people[sid] = dict(m, grade=grade, name=name, busy=set(m.get('busy') or []))
        if m.get('priority') == 'skip':
            target[sid] = 0
            continue
        if grade not in seniors | juniors or m.get('dept') not in depts:
            raise ScheduleError(f'{name} 的年级或部门无效，请先核对。')
        if not (m.get('uploaded') or m.get('busy')):
            raise ScheduleError(f'{name} 尚未提交课表，请先补交或标为不排。')
        target[sid] = 1 if grade in leads else 2

    result = {f'{t}|{dept}': [] for t in times for dept in depts}
    locked = cfg.get('locked') or {}
    fixed = Counter()
    for k, ids in locked.items():
        if k not in result or not isinstance(ids, list) or len(set(ids)) != len(ids):
            raise ScheduleError(f'锁定岗位 {k} 已失效或存在重复，请解锁。')
        t, dept = k.rsplit('|', 1)
        for sid in ids:
            p = people.get(sid)
            if not p or p['dept'] != dept or t in p['busy'] or not target[sid]:
                raise ScheduleError(f'锁定岗位 {k} 与成员、部门或课表冲突，请解锁。')
            fixed[sid] += 1
            if fixed[sid] > target[sid]:
                raise ScheduleError(f"{p['name']} 已锁定 {fixed[sid]} 次，超过每周 {target[sid]} 次。")

    model = Model()
    x, by_time, by_cell, senior_at = {}, defaultdict(list), defaultdict(list), defaultdict(list)
    for sid, p in people.items():
        n = target[sid]
        if not n:
            continue
        week, daily = [], defaultdict(list)
        for t, (day, _) in times.items():
            k = f"{t}|{p['dept']}"
            if t in p['busy'] or (k in locked and sid not in locked[k]):
                continue
            i = x[sid, t] = model.var(rng.random() * .001, binary=True)
            if k in locked:
                model.limit([i], 1, 1)
            week.append(i)
            daily[day].append(i)
            by_time[t].append(i)
            by_cell[k].append(i)
            if p['grade'] in seniors:
                senior_at[t].append(i)
        if len(week) < n:
            raise ScheduleError(f"{p['name']} 需要 {n} 次，扣除课程和锁定岗位后只有 {len(week)} 个可排大节。")
        model.limit(week, n, n)
        if n > 1:
            for group in daily.values():
                if len(group) > 1:
                    model.limit(group, hi=1, minus=[model.var(10)])

    total = sum(target.values())
    low, rem = divmod(total, len(times))
    for t, (day, slot) in times.items():
        if not senior_at[t]:
            weekday = '一二三四五六日'[int(day)] if str(day) in '0123456' else str(day)
            raise ScheduleError(f'周{weekday} {slot} 节没有可排的大二或大三，请核对课表和锁定岗位。')
        model.limit(senior_at[t], lo=1)
        model.limit(by_time[t] + [model.var(5)], lo=low)
        model.limit(by_time[t], hi=low + int(bool(rem)), minus=[model.var(5)])
    available = sum(target[s] for s in people if people[s]['grade'] in seniors)
    if available < len(times):
        raise ScheduleError(f'共 {len(times)} 个大节，只有 {available} 个大二、大三人次。')
    for group in by_cell.values():
        model.limit(group + [model.var(1)], lo=1)
    for pair in cfg.get('pairs') or []:
        for t in times:
            a, b = x.get((pair['a'], t)), x.get((pair['b'], t))
            if a is None or b is None or a == b:
                continue
            if pair['type'] == 'apart':
                model.limit([a, b], hi=1, minus=[model.var(50)])
            elif pair['type'] == 'together':
                both = model.var(-25)
                model.limit([both], hi=0, minus=[a])
                model.limit([both], hi=0, minus=[b])

    solution, score = model.solve()
    for (sid, t), i in x.items():
        if solution[i] > .5:
            p = people[sid]
            result[f"{t}|{p['dept']}"].append({f: p[f] for f in ('sid', 'name', 'grade')})
    for k, ids in locked.items():
        result[k].sort(key=lambda row: ids.index(row['sid']))

    # 从实际返回的名单重新计数，包括零次成员和完全空白的时段。
    counts, daily, coverage = Counter(), defaultdict(Counter), []
    for t, (day, slot) in times.items():
        seen, opened = set(), []
        for dept in depts:
            k = f'{t}|{dept}'
            ids = [row['sid'] for row in result[k]]
            if k in locked and ids != locked[k]:
                raise ScheduleError(f'{k} 锁定名单校验失败。')
            if ids:
                opened.append(dept)
            for sid in ids:
                p = people[sid]
                if sid in seen or p['dept'] != dept or t in p['busy']:
                    raise ScheduleError(f'{k} 出现重复、部门或课程冲突。')
                seen.add(sid)
                counts[sid] += 1
                daily[sid][day] += 1
        if not any(people[s]['grade'] in seniors for s in seen):
            raise ScheduleError(f'{t} 没有大二或大三。')
        coverage.append(dict(day=day, slot=slot, depts=opened, closed=[d for d in depts if d not in opened]))
    stats = []
    for sid, p in people.items():
        if counts[sid] != target[sid]:
            raise ScheduleError(f"{p['name']} 周次数不符：应排 {target[sid]} 次，实际 {counts[sid]} 次。")
        stats.append(dict(sid=sid, name=p['name'], grade=p['grade'], dept=p.get('dept'),
                          count=counts[sid], target=target[sid], maxDay=max(daily[sid].values(), default=0)))
    by_dept = []
    for dept in depts:
        ids = [s for s in people if target[s] and people[s]['dept'] == dept]
        n = sum(target[s] for s in ids)
        by_dept.append(dict(dept=dept, people=len(ids), need=n, offer=n, got=sum(counts[s] for s in ids)))
    return dict(assignments=result, stats=stats, coverage=coverage, score=score, violations=[], perGroup=0,
                target=dict(lead=1, grade2=2, junior=2, other=2),
                capacity=dict(need=total, offer=total, people=sum(bool(n) for n in target.values()), byDept=by_dept))
