"""CPU contracts for one policy-bound agent-desktop conversation restoration."""
import json
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

from tools import claude_desktop_restore as ui

SID = '11111111-2222-4333-8444-555555555555'
REF = '@skzkvsdrrhvaj:e1'


def find_envelope(title, *, total=1, matches=None, truncated=False):
    if matches is None:
        matches = [{'role': 'button', 'name': title, 'interactive': True, 'states': [], 'ref_id': REF}]
    return {'command': 'find', 'ok': True,
            'data': {'matches': matches, 'snapshot_id': 'skzkvsdrrhvaj',
                     'total_matches': total if matches else 0, 'truncated': truncated}}


class RestorationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name)/'session.json'
        self.row = {'sessionId': 'local_'+SID, 'cliSessionId': SID, 'title': 'Exact diagnostic', 'lastFocusedAt': 10}
        self.path.write_text(json.dumps(self.row))
        self.find = find_envelope(self.row['title'])

    def test_current_unique_invokable_button_is_returned(self):
        self.assertEqual(ui.unique_button(self.find, title=self.row['title']), REF)

    def test_incomplete_walk_never_selects_a_button(self):
        for envelope in (find_envelope(self.row['title'], truncated=True),
                         {'data': {}}, {'data': {'truncated': False}}):
            with self.subTest(envelope=envelope), self.assertRaises(ValueError):
                ui.unique_button(envelope, title=self.row['title'])

    def test_ambiguous_disabled_or_wrong_title_never_selects_a_button(self):
        title = self.row['title']
        variants = [
            find_envelope(title, total=2, matches=[{'role': 'button', 'name': title, 'interactive': True,
                                                    'states': [], 'ref_id': REF}] * 2),
            find_envelope('Other title'),
            find_envelope(title, matches=[{'role': 'button', 'name': title, 'interactive': True,
                                           'states': ['disabled'], 'ref_id': REF}]),
            find_envelope(title, matches=[{'role': 'link', 'name': title, 'interactive': True,
                                           'states': [], 'ref_id': REF}]),
            find_envelope(title, matches=[{'role': 'button', 'name': title, 'interactive': False,
                                           'states': [], 'ref_id': REF}]),
            find_envelope(title, matches=[{'role': 'button', 'name': title, 'interactive': True,
                                           'states': [], 'ref_id': 'stale-1'}]),
        ]
        for envelope in variants:
            with self.subTest(envelope=envelope), self.assertRaises(ValueError):
                ui.unique_button(envelope, title=title)

    def test_visible_window_requires_the_verified_pid_single_match(self):
        sc = {'data': [{'pid': 17, 'app_name': 'claude.exe', 'visible': True, 'minimized': False},
                       {'pid': 18, 'app_name': 'claude.exe', 'visible': True, 'minimized': False}]}
        self.assertEqual(ui.visible_window(sc, pid=18), 'claude.exe')
        for rows in ([], [{'pid': 17, 'app_name': 'claude.exe', 'visible': True, 'minimized': True}],
                     [{'pid': 17, 'app_name': 'claude.exe', 'visible': True, 'minimized': False}] * 2):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                ui.visible_window({'data': rows}, pid=17)

    def test_semantic_click_once_then_exact_focus_proof(self):
        calls = []; row = self.row; path = self.path
        class Server:
            def call(self, name, args, **kwargs):
                calls.append((name, args))
                if name == 'desktop_list_windows':
                    return {'structuredContent': {'data': [
                        {'pid': 17, 'app_name': 'claude.exe', 'visible': True, 'minimized': False}]}}
                if name == 'desktop_find':
                    return {'structuredContent': self_find}
                path.write_text(json.dumps(dict(row, lastFocusedAt=11)))
                return {'structuredContent': {'command': 'click', 'ok': True}}
        self_find = find_envelope(row['title'])
        class System:
            def matches(self, value): return True
        with patch.object(ui, 'search_catalog', side_effect=lambda server, name, *a, **k: [{'name': name}]):
            result = ui.restore(Server(), System(), {'pid': 17}, path, SID, deadline=time.monotonic()+3)
        self.assertEqual(result['click_count'], 1)
        self.assertEqual(result['method'], 'agent_desktop')
        self.assertEqual(calls[-1], ('desktop_click', {'ref_id': REF}))
        self.assertFalse(any('x' in args or 'y' in args for _, args in calls))

    def test_ambiguous_sidebar_performs_no_input(self):
        calls = []
        ambiguous = find_envelope(self.row['title'], total=2,
                                  matches=self.find['data']['matches'] * 2)
        class Server:
            def call(self, name, args, **kwargs):
                calls.append(name)
                if name == 'desktop_list_windows':
                    return {'structuredContent': {'data': [
                        {'pid': 17, 'app_name': 'claude.exe', 'visible': True, 'minimized': False}]}}
                return {'structuredContent': ambiguous}
        with patch.object(ui, 'search_catalog', side_effect=lambda server, name, *a, **k: [{'name': name}]):
            with self.assertRaises(ValueError):
                ui.restore(Server(), None, {'pid': 17}, self.path, SID, deadline=time.monotonic()+3)
        self.assertNotIn('desktop_click', calls)


if __name__ == '__main__':
    unittest.main()
