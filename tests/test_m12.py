"""M12 regressions for state, authorization, duplicate IDs and diagnostic privacy."""
import json
import httpx
import tempfile
import unittest
from threading import Event, Lock
from types import SimpleNamespace
from unittest.mock import patch
from pathlib import Path

from dive import desktop
from dive.authorization import confirmation_reason
from dive.grounding import Target
from dive.planner import ACTION_TOOLS, respond
from dive.trace import ExecutionTrace
from dive.reasoning import StrataBrain


class M12Tests(unittest.TestCase):
    def test_malformed_stream_blocks_entire_turn(self):
        first = {"index": 0, "id": "one", "function": {"name": "workspace", "arguments": '{"number":"3"}'}}
        def event(*parts, finish=None):
            choice = {"delta": {"tool_calls": parts}, "finish_reason": finish}
            return "data: " + json.dumps({"choices": [choice]}) + "\n\n"

        end = event(finish="tool_calls")
        partial = {"index": 1, "id": "two", "function": {"name": "workspace", "arguments": "{"}}
        for payload in (event(first, partial) + end, event(first) + "data: {\n\n",
                        event(dict(first, index=-1)) + end, event(first) + end + event(first),
                        'data: {"choices":[{"delta":null}]}\n\n'):
            with self.subTest(payload=payload):
                brain = object.__new__(StrataBrain)
                brain.timeout = 5
                brain._client = SimpleNamespace(headers={})
                transport = httpx.MockTransport(lambda _: httpx.Response(200, text=payload))
                client = httpx.AsyncClient(transport=transport)
                messages = [{"role": "system", "content": ""}, {"role": "user", "content": "Switch to workspace 3"}]
                context = SimpleNamespace(previous="0x1", snapshot=lambda refresh=False: {"active_window": {"address": "0x1"}})
                with patch.object(StrataBrain, "_payload", return_value={}), patch(
                    "dive.reasoning.httpx.AsyncClient", return_value=client
                ), patch.object(desktop, "dispatch") as dispatch:
                    answer = "".join(respond(brain, messages, True, context=context))
                dispatch.assert_not_called()
                self.assertIn("Malformed", answer)

    def test_risk_cannot_be_overridden_by_visual_assessment(self):
        evidence = {'label': 'Delete', 'nearby': '', 'effect': 'ordinary_control'}
        point = Target(10, 10, 'Deixis')
        self.assertEqual(confirmation_reason('click_target', {'target': 'Settings'}, {'class': 'fixture'}, point, evidence=evidence), 'consequential_target')
        self.assertIsNone(confirmation_reason('click_target', {'target': 'Settings'}, {'class': 'fixture'}, point, evidence={'label': 'Settings', 'nearby': '', 'effect': 'navigation'}))
        self.assertEqual(confirmation_reason('click_target', {'target': 'OK'}, {'class': 'fixture'}, point, evidence={'label': 'OK', 'nearby': 'Delete all documents', 'effect': 'ordinary_dialog'}), 'consequential_target')
        self.assertIsNone(confirmation_reason('shortcut', {'keys': 'alt+Return'}, {'class': 'org.gnome.Papers'}))
        self.assertEqual(confirmation_reason('shortcut', {'keys': 'alt+Return'}, {'class': 'other'}), 'unrecognized_shortcut')

    def test_named_media_idempotence_and_selection(self):
        players = [{'player': 'chromium.instance1', 'status': 'Playing'}, {'player': 'tidal-hifi', 'status': 'Playing'}]
        with patch('dive.desktop.media_players', return_value=players), patch('dive.desktop.run') as run:
            self.assertTrue(desktop.media('play', 'tidal')['already_satisfied'])
            run.assert_not_called()
            run.side_effect = [b'', b'Paused']
            self.assertTrue(desktop.media('pause', 'tidal')['verified'])
            self.assertEqual(run.call_args_list[0].args, ('playerctl', '--player', 'tidal-hifi', 'pause'))
            with self.assertRaises(ValueError):
                desktop.media('pause', 'current')

    def test_media_recovery_requires_changed_observed_state(self):
        for changed in (True, False):
            execution = []
            replies = [SimpleNamespace(content='', tool_calls=[{'id': str(n), 'function': {'name': 'media', 'arguments': '{"operation":"play","player":"tidal"}'}}]) for n in (1, 2)]
            replies.append(SimpleNamespace(content='Done', tool_calls=[]))
            brain = SimpleNamespace(stream_plan=lambda *_: replies.pop(0))
            def media(**args):
                execution.append(args)
                return {'player': 'tidal-hifi', 'status': 'Playing' if len(execution) > 1 else 'Paused', 'verified': len(execution) > 1, 'input_delivered': True}
            players = [{'player': 'tidal-hifi', 'status': 'Stopped'}, {'player': 'tidal-hifi', 'status': 'Paused' if changed else 'Stopped'}]
            with patch('dive.desktop.resolve_player', side_effect=players), patch.dict(ACTION_TOOLS, {'media': (media, ACTION_TOOLS['media'][1])}):
                list(respond(brain, [{'role': 'system', 'content': ''}, {'role': 'user', 'content': 'Play music in Tidal.'}], True, cancelled=Event()))
            self.assertEqual(len(execution), 2 if changed else 1)

    def test_window_state_does_not_toggle_when_already_satisfied(self):
        window = {'address': '0x1', 'fullscreen': 2, 'floating': False}
        with patch('dive.desktop.resolve_window', return_value='0x1'), patch('dive.desktop.hypr', return_value=[window]), patch('dive.desktop.dispatch') as dispatch:
            self.assertTrue(desktop.window_state('current', 'fullscreen')['already_satisfied'])
            dispatch.assert_not_called()

    def test_repeated_id_dispatches_once(self):
        execution = []
        call = {'id': 'same', 'function': {'name': 'workspace', 'arguments': '{"number":"3"}'}}
        replies = [SimpleNamespace(content='', tool_calls=[call, call]), SimpleNamespace(content='', tool_calls=[call]), SimpleNamespace(content='Done', tool_calls=[])]
        brain = SimpleNamespace(stream_plan=lambda *_: replies.pop(0))
        original = ACTION_TOOLS['workspace']
        with patch.dict(ACTION_TOOLS, {'workspace': (lambda number: execution.append(number) or {'verified': True}, original[1])}):
            list(respond(brain, [{'role': 'system', 'content': ''}, {'role': 'user', 'content': 'Switch to workspace 3'}], True, cancelled=Event()))
        self.assertEqual(execution, ['3'])

    def test_streamed_fragments_and_incomplete_call(self):
        def delta(part, finish=None):
            return {'choices': [{'delta': {'tool_calls': [part]} if part else {}, 'finish_reason': finish}]}
        fragments = [
            delta({'index': 0, 'id': 'call_1', 'function': {'name': 'work', 'arguments': '{"num'}}),
            delta({'index': 0, 'id': 'call_1', 'function': {'name': 'space', 'arguments': 'ber":"3"}'}}),
        ]
        for finish in ('tool_calls', 'length'):
            lines = fragments + [delta(None, finish)]
            payload = ''.join('data: '+json.dumps(line)+'\n\n' for line in lines)+'data: [DONE]\n\n'
            brain = object.__new__(StrataBrain)
            brain.timeout = 10
            brain._close_lock = Lock()
            brain._closed = False
            brain._client = httpx.Client()
            client = httpx.AsyncClient(transport=httpx.MockTransport(lambda _: httpx.Response(200, text=payload)))
            with patch.object(StrataBrain, '_payload', return_value={}), patch('dive.reasoning.httpx.AsyncClient', return_value=client):
                reply = brain.stream_plan([], [], Event(), lambda _: None)
            brain.close()
            if finish == 'tool_calls':
                self.assertEqual(reply.tool_calls, [{'id': 'call_1', 'type': 'function', 'function': {'name': 'workspace', 'arguments': '{"number":"3"}'}}])
            else:
                self.assertEqual(reply.tool_calls, [])

    def test_trace_redacts_and_bounds(self):
        with tempfile.TemporaryDirectory() as directory, patch('dive.trace.trace_dir', return_value=Path(directory)):
            for _ in range(14):
                trace = ExecutionTrace()
                trace.tool(1, 'write_text', {'text': 'private credential', 'operation': 'play', 'target': 'private label'})
            paths = list(Path(directory).glob('*.jsonl'))
            self.assertEqual(len(paths), 12)
            saved = ''.join(path.read_text() for path in paths)
            self.assertNotIn('private', saved)
            self.assertIn('"operation": "play"', saved)
            self.assertEqual(paths[0].stat().st_mode & 0o777, 0o600)


if __name__ == '__main__':
    unittest.main()
