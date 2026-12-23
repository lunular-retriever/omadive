"""M19 authorization and ephemeral workflow steering regressions."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from PIL import Image
from dive import desktop
from dive.grounding import Target
from dive.guidance import GuidedSession
from dive.memory import Memory, adapt_workflow, invocation
from dive.planner import respond, ACTION_TOOLS
from dive.session import delegation, correction, command, question
from dive.task import TaskState


class SteeringTests(unittest.TestCase):
    def setUp(self):
        self.window = {'address': '0x1', 'class': 'fixture', 'title': 'Settings',
                       'pid': 42, 'workspace': {'id': 4}, 'at': [0, 0], 'size': [100, 100]}
        self.guide = GuidedSession('Enable Breeze', self.window)
        self.guide.last_highlighted_control = 'Breeze'
        self.shot = desktop.Capture(Image.new('RGB', (100, 100)), (0, 0), (100, 100), self.window)
        self.context = SimpleNamespace(previous='0x1', snapshot=lambda refresh=False: {'active_window': self.window})

    def test_explicit_delegation_and_controls(self):
        for text in ['What does Breeze do?', 'Could you explain that?', 'Maybe enable it', 'Enable something else', 'Do not click that']:
            self.assertIsNone(delegation(text, self.guide), text)
        self.assertEqual(delegation('Click that for me.', self.guide).target, 'Breeze')
        self.assertTrue(delegation('Enable this option.', self.guide).desired)
        self.assertFalse(delegation('Actually, leave it off.', self.guide).desired)
        self.assertTrue(delegation('Do the remaining steps for me.', self.guide).remaining)
        self.assertTrue(correction("Don't open the browser."))
        self.assertEqual(command("I'll do the rest myself."), 'takeover')
        self.assertEqual(command('Continue from here.'), 'resume')
        self.assertEqual(command("That's enough."), 'end')
        self.assertTrue(question("That one."))
        self.assertIsNone(delegation("That one.", self.guide))

    def test_delegation_cannot_mutate_another_control_or_reuse_step(self):
        task = TaskState(guidance=self.guide, delegation=delegation('Disable this option', self.guide))
        target = Target(50, 50, 'AT-SPI', 'Breeze', False, role='checkbox')
        calls = iter([('click_target', {'target': 'Unrelated'}), ('click_target', {'target': 'Unrelated'}),
                      ('verify_outcome', {'achieved': True, 'evidence': 'Unchecked'})])
        count = [0]

        def plan(messages, schemas, *_):
            names = {schema['function']['name'] for schema in schemas}
            self.assertFalse(names.intersection(ACTION_TOOLS))
            name, args = next(calls, ('', {}))
            count[0] += 1
            return SimpleNamespace(content='Observed.', tool_calls=[{'id': str(count[0]), 'function': {'name': name, 'arguments': json.dumps(args)}}] if name else [])

        with patch('dive.planner.locate', return_value=target) as locate, patch('dive.planner.accessibility_target', return_value=target), patch('dive.desktop.hypr', return_value=self.window), patch('dive.desktop.click') as click:
            list(respond(SimpleNamespace(stream_plan=plan), [{'role': 'system', 'content': ''}, {'role': 'user', 'content': 'Disable this option'}], True, capture_screen=lambda: self.shot, context=self.context, task=task))
            self.assertEqual(locate.call_count, 1)
            self.assertEqual(locate.call_args.args[1], 'Breeze')
            click.assert_not_called()
            self.assertIs(task.guidance, self.guide)

    def test_navigation_cannot_satisfy_scoped_setting_request(self):
        task = TaskState(guidance=self.guide, delegation=delegation('Disable this option', self.guide))
        target = Target(50, 50, 'AT-SPI', 'Breeze', False, role='button')
        replies = iter([SimpleNamespace(content='', tool_calls=[{'id': '1', 'function': {'name': 'click_target', 'arguments': '{"target":"Breeze"}'}}]), SimpleNamespace(content='Done.', tool_calls=[])])
        brain = SimpleNamespace(stream_plan=lambda *_: next(replies, SimpleNamespace(content='Done.', tool_calls=[])))
        evidence = {'matches': True, 'label': 'Breeze', 'effect': 'navigation', 'state': 'satisfied', 'nearby': ''}
        with patch('dive.planner.locate', return_value=target), patch('dive.planner.assess_target', return_value=evidence), patch('dive.desktop.hypr', return_value=self.window), patch('dive.desktop.click') as click:
            reply = ''.join(respond(brain, [{'role': 'system', 'content': ''}, {'role': 'user', 'content': 'Disable this option'}], True, capture_screen=lambda: self.shot, context=self.context, task=task))
            click.assert_not_called()
            self.assertNotEqual(task.status, 'completed')
            self.assertNotEqual(reply, 'Done.')

    def test_delegated_button_hover_is_not_verified_completion(self):
        self.guide.objective = 'Click Breeze'
        task = TaskState(guidance=self.guide, delegation=delegation('Click that for me', self.guide))
        target = Target(50, 50, 'AT-SPI', 'Breeze', role='button')
        calls = iter([
            ('click_target', {'target': 'Breeze'}),
            ('verify_outcome', {'achieved': True, 'evidence': 'The button was clicked', 'reply': 'Done.'}),
        ])
        def plan(*_):
            name, args = next(calls, ('', {}))
            return SimpleNamespace(content='Done.', tool_calls=[{'id': name, 'function': {'name': name, 'arguments': json.dumps(args)}}] if name else [])

        controls = {'elements': [{'role': 'button', 'name': 'Breeze'}]}
        with patch('dive.planner.locate', return_value=target), patch('dive.planner.accessibility_target', return_value=target), patch('dive.planner.inspect_accessibility', return_value=controls), patch('dive.planner.visual_change', return_value=True), patch('dive.desktop.hypr', return_value=self.window), patch('dive.desktop.click') as click:
            reply = ''.join(respond(SimpleNamespace(stream_plan=plan), [{'role': 'system', 'content': ''}, {'role': 'user', 'content': 'Click that for me'}], True, capture_screen=lambda: self.shot, context=self.context, task=task))
            click.assert_called_once()
            self.assertEqual(task.status, 'unverified')
            self.assertIn("couldn't confirm", reply)

    def test_cancelled_grounding_cannot_deliver_input(self):
        token = Event()
        task = TaskState(guidance=self.guide, delegation=delegation('Enable this option', self.guide))
        target = Target(50, 50, 'AT-SPI', 'Breeze', False, role='checkbox')

        def locate(*_, **__):
            token.set()
            return target

        brain = SimpleNamespace(stream_plan=lambda *_: SimpleNamespace(content='', tool_calls=[{'id': '1', 'function': {'name': 'click_target', 'arguments': '{"target":"Breeze"}'}}]))
        with patch('dive.planner.locate', side_effect=locate), patch('dive.desktop.hypr', return_value=self.window), patch('dive.desktop.click') as click:
            list(respond(brain, [{'role': 'system', 'content': ''}, {'role': 'user', 'content': 'Enable this option'}], True, cancelled=token, capture_screen=lambda: self.shot, context=self.context, task=task))
            click.assert_not_called()
            self.assertEqual(task.status, 'cancelled')

    def test_steer_before_workflow_worker_resolves_invocation(self):
        with TemporaryDirectory() as tmp:
            store = Memory(Path(tmp) / 'memory.sqlite3')
            previous = store.put('workflow', {'name': 'Old Setup', 'steps': [{'kind': 'app', 'application': 'Papers', 'workspace': 2}]})
            current = store.put('workflow', {'name': 'New Setup', 'steps': [{'kind': 'app', 'application': 'Calculator', 'workspace': 2}]})
            task = TaskState(workflow=previous)
            # The GUI binds an unrelated accepted objective before its worker starts.
            task.begin('Prepare my New Setup', True)
            self.assertIsNone(task.workflow)
            messages = [{'role': 'system', 'content': ''}, {'role': 'user', 'content': 'Prepare my New Setup'}, {'role': 'assistant', 'content': 'Interrupted'}, {'role': 'user', 'content': 'Actually use workspace 4 instead of workspace 2'}]
            with patch('dive.planner.run_workflow', return_value='Completed.') as execute:
                self.assertEqual(''.join(respond(SimpleNamespace(), messages, True, task=task, memory=store)), 'Completed.')
                revised = execute.call_args.args[1]
                self.assertEqual(revised['name'], current['name'])
                self.assertEqual(revised['steps'], [{'kind': 'app', 'application': 'Calculator', 'workspace': 4}])
                self.assertEqual(store.entries('workflow'), [current, previous])

    def test_ephemeral_adjustments_and_continuity(self):
        with TemporaryDirectory() as tmp:
            store = Memory(Path(tmp) / 'memory.sqlite3')
            original = store.put('workflow', {'name': 'Study Setup', 'steps': [{'kind': 'app', 'application': 'Calculator', 'workspace': 2}, {'kind': 'app', 'application': 'Firefox', 'workspace': 2}]})
            definition, suffix = invocation(store, 'Prepare my Study Setup, but use workspace 4 instead of workspace 2 today.', store.entries('workflow'))
            revised = adapt_workflow(definition, suffix)
            self.assertEqual(revised['steps'][0]['workspace'], 4)
            revised = adapt_workflow(revised, "Don't open the browser.")
            self.assertEqual(len(revised['steps']), 1)
            self.assertEqual(store.entries('workflow'), [original])
            with self.assertRaises(ValueError):
                adapt_workflow(revised, 'Do something else')
            task = TaskState()
            task.begin('Prepare study setup', True)
            task.record('launch', {'desktop_id': 'Calculator'}, {'verified': True})
            task.workflow = revised
            task.begin('Actually use workspace 5 instead', True)
            self.assertEqual(task.root_objective, 'Prepare study setup')
            self.assertEqual(len(task.results), 1)
            self.assertEqual(task.workflow, revised)
