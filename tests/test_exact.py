import sys
import unittest
from collections import Counter
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
import scheduler


def member(sid, grade, dept='A', **kw):
    return dict(sid=sid, name=sid, grade=grade, dept=dept, uploaded=True, **kw)


def config(n=2, **kw):
    return dict(days=list(range(n)), slots=[dict(id='am'), dict(id='pm', enabled=False)],
                depts=[dict(id='A'), dict(id='B')], **kw)


class Exact(unittest.TestCase):
    def test_no_freshman_required(self):
        r = scheduler.generate([member('s', 25)], config(targetGrade2=4, perGroup=3))
        self.assertEqual([len(g) for g in r['assignments'].values()], [1, 0, 1, 0])

    def test_cross_department_and_lock(self):
        people = [member('a', 24), member('b', 24, busy=['0|am']),
                  member('c', 26, 'B'), member('d', 25, priority='skip')]
        r = scheduler.generate(people, config(locked={'0|am|A': ['a']}))
        self.assertEqual([p['count'] for p in r['stats']], [1, 1, 2, 0])
        self.assertEqual(r['assignments']['1|am|A'][0]['sid'], 'b')

    def test_only_freshmen(self):
        with self.assertRaisesRegex(scheduler.ScheduleError, '大二'):
            scheduler.generate([member('a', 26)], config(gradeMix={'enabled': False}))

    def test_overlocked(self):
        with self.assertRaisesRegex(scheduler.ScheduleError, '超过'):
            scheduler.generate([member('a', 24)], config(locked={'0|am|A': ['a'], '1|am|A': ['a']}))

    def test_scarce_senior(self):
        people = [member('a', 24), member('b', 24, busy=['0|am', '1|am']),
                  member('c', 24, busy=['0|am', '1|am'])]
        with self.assertRaisesRegex(scheduler.ScheduleError, '同时覆盖'):
            scheduler.generate(people, config(3))

    def test_not_enough_free_times(self):
        with self.assertRaisesRegex(scheduler.ScheduleError, '只有 1'):
            scheduler.generate([member('a', 25, busy=['1|am'])], config())

    def test_missing_schedule(self):
        with self.assertRaisesRegex(scheduler.ScheduleError, '未提交'):
            scheduler.generate([dict(member('a', 25), uploaded=False)], config())

    def test_bad_solver_output_caught(self):
        with patch.object(scheduler.Model, 'solve', return_value=([1]*100, 0)):
            with self.assertRaisesRegex(scheduler.ScheduleError, '周次数'):
                scheduler.generate([member('a', 24), member('b', 25)], config())


def audit_local():
    import app
    cfg, ms = app.settings(), app.members()
    targets = {sid: 0 if m.get('priority') == 'skip' else 1 if int(m['grade']) == 24 else 2
               for sid, m in ms.items()}
    sizes, senior_counts = Counter(), Counter()
    for seed in range(1, 21):
        assignments = scheduler.generate(list(ms.values()), cfg, seed)['assignments']
        counts = Counter()
        for day in cfg['days']:
            for slot in cfg['slots']:
                if not slot.get('enabled', True):
                    continue
                tag = f"{day}|{slot['id']}"
                ids = []
                for dept in cfg['depts']:
                    for row in assignments[tag + '|' + dept['id']]:
                        sid = row['sid']
                        assert ms[sid]['dept'] == dept['id'] and tag not in ms[sid]['busy']
                        ids.append(sid)
                assert ids and len(ids) == len(set(ids))
                seniors = sum(int(ms[s]['grade']) in (24, 25) for s in ids)
                assert seniors >= 1
                sizes[len(ids)] += 1
                senior_counts[seniors] += 1
                counts.update(ids)
        assert all(counts[s] == targets[s] for s in ms)
    print('20 runs:', len(ms), 'members;', sum(counts.values()), 'shifts per week;',
          sum(sizes.values()), 'slots; sizes:', sizes, 'seniors:', senior_counts)


if __name__ == '__main__':
    if '--local' in sys.argv:
        audit_local()
    else:
        unittest.main()
