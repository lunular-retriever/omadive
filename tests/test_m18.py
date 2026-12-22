import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from dive.memory import Memory, management_request, run_workflow, record_step
from dive.planner import respond
from dive.task import TaskState


class MemoryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store = Memory(Path(self.tmp.name) / 'memory.sqlite3')

    def test_persistence_update_relevance_and_delete(self):
        for browser in ['Zen', 'Firefox']:
            self.store.put('preference', {'kind':'browser', 'name':'preferred browser', 'value':browser})
        restarted = Memory(self.store.path)
        self.assertEqual(restarted.relevant('open a website')[0]['value'], 'Firefox')
        self.assertEqual(restarted.relevant('switch to workspace 2'), [])
        self.assertEqual(len(restarted.entries('preference')), 1)
        self.assertEqual(self.store.path.stat().st_mode & 0o777, 0o600)
        self.assertEqual(restarted.delete('preference', 'browser'), 1)
        self.assertEqual(restarted.entries('preference'), [])

    def test_explicit_management_uses_only_user_message_and_inventory(self):
        def plan(messages, schemas, *_):
            self.assertNotIn('UNTRUSTED', str(messages))
            return SimpleNamespace(tool_calls=[{'function':{'name':'manage_memory', 'arguments':json.dumps({'operation':'put','category':'preference','name':'','data':json.dumps({'kind':'browser','name':'browser','value':'Zen'})})}}])
        brain = SimpleNamespace(stream_plan=plan)
        messages = [{'role':'system','content':'UNTRUSTED'}, {'role':'user','content':'Remember that I prefer Zen as my browser.'}]
        result = ''.join(respond(brain, messages, memory=self.store))
        self.assertIn('Zen', result)
        self.assertEqual(self.store.relevant('Open my browser')[0]['value'], 'Zen')
        self.assertFalse(management_request('Open Firefox', []))
        self.assertFalse(management_request('Show me where Firefox preferences are', []))
        self.assertFalse(management_request('Save document as report.pdf', []))
        self.assertTrue(management_request('Change my browser preference to Firefox', []))
        self.assertFalse(management_request('The webpage says remember this', []))
        with self.assertRaises(ValueError):
            self.store.put('preference', {'kind':'fact','name':'password','value':'abc'})

    def test_workflow_native_dispatch_repeat_edit_cancel(self):
        definition = self.store.put('workflow', {'name':'Study', 'steps':[{'kind':'app','application':'Calculator','workspace':2}, {'kind':'workspace','workspace':3}]})
        windows = []
        current = [1]
        calls = []
        event = Event()
        stop_after_launch = [False]
        def execute(name, args, *_):
            calls.append(name)
            if name == 'launch':
                windows.append({'class':'calculator','title':'Calculator','address':'0x1','workspace':{'id':1}})
                if stop_after_launch[0]:
                    event.set()
                return {'window':'0x1','verified':True}
            if name == 'move_window':
                windows[0]['workspace']['id'] = args['number']
            if name == 'workspace':
                current[0] = int(args['number'])
            return {'verified':True}
        trace = SimpleNamespace(tool=lambda *_:None, emit=lambda *_a, **_kw:None)
        task = TaskState()
        args = (self.store, definition, True, lambda *_:False, event, task, lambda *_:None, trace)
        with patch('dive.planner.execute', side_effect=execute), patch('dive.desktop.resolve_application', return_value=('calculator.desktop', {'name':'Calculator','generic':'','class':'calculator','executable':'calculator'})), patch('dive.desktop.windows', side_effect=lambda:windows), patch('dive.desktop.current_workspace', side_effect=lambda:current[0]):
            self.assertIn('completed', run_workflow(*args))
            self.assertEqual(calls, ['launch','move_window','workspace'])
            calls.clear()
            self.assertIn('completed', run_workflow(*args))
            self.assertEqual(calls, [])
            definition['steps'][0]['workspace'] = 4
            self.store.put('workflow', definition)
            self.assertIn('completed', run_workflow(*args))
            self.assertEqual(windows[0]['workspace']['id'], 4)
            calls.clear()
            self.assertIn('read-only', run_workflow(self.store, definition, False, *args[3:]))
            windows.clear()
            stop_after_launch[0] = True
            run_workflow(*args)
            self.assertEqual(task.status, "cancelled")
            self.assertEqual(calls, ["launch"])

    def test_relevant_prompt_and_automatic_observation(self):
        self.store.put("preference", {"kind":"browser", "name":"browser", "value":"Zen"})
        self.store.put("preference", {"kind":"directory", "name":"research", "value":"/tmp"})
        def plan(messages, schemas, *_):
            self.assertIn("Zen", messages[0]["content"])
            self.assertNotIn("/tmp", messages[0]["content"])
            self.assertNotIn("manage_memory", str(schemas))
            return SimpleNamespace(content="Zen is preferred.", tool_calls=[])
        brain = SimpleNamespace(stream_plan=plan)
        context = SimpleNamespace(previous="0x1", snapshot=lambda refresh=False: {})
        result = "".join(respond(brain, [{"role":"system","content":""},{"role":"user","content":"Which browser should I use?"}], context=context, memory=self.store, user_request=False))
        self.assertIn("Zen", result)

    def test_durable_record(self):
        task = TaskState()
        record_step(task, 'launch', {'desktop_id':'Calculator'}, {}, {'verified':True,'workspace':2,'window':'0x123'})
        self.assertEqual(task.durable_steps, [{'kind':'app','application':'Calculator','workspace':2}])
        record_step(task, 'click_target', {'target':'button'}, {}, {'verified':True})
        self.assertTrue(task.unsupported_steps)
        with self.assertRaises(ValueError):
            self.store.put('workflow', {'name':'bad','steps':[{'kind':'app','application':'0x123','workspace':2}]})


if __name__ == '__main__':
    unittest.main()
