"""Deterministic model → planner → desktop → observation scenarios."""
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
import unittest
from unittest.mock import patch

import httpx

from agent_fixture import AgentFixture, stream
from dive.guidance import GuidedSession
from dive.memory import Memory
from dive.planner import respond
from dive.reasoning import StrataBrain
from dive.session import delegation
from dive.task import TaskState
from dive.trace import trace_dir


LAUNCH = ("launch", {"desktop_id": "Calculator"})
MOVE = ("move_window", {"address": "Calculator", "number": 3})
TOGGLE = ("click_target", {"target": "Night Light"})
CLAIM = ("verify_outcome", {"achieved": True, "evidence": "The switch is on", "reply": "Enabled."})


class AgentPipeline(unittest.TestCase):
    def setUp(self):
        self.directory = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, XDG_STATE_HOME=str(self.directory / "state")))
        self.memory = Memory(self.directory / "memory.sqlite3")
        self.sim = self.enterContext(AgentFixture())
        self.task = TaskState()
        self.cancel = Event()

    def ask(self, request, *responses, **kwargs):
        self.sim.responses.extend(responses)
        brain = StrataBrain()
        messages = [{"role": "system", "content": ""}, {"role": "user", "content": request}]
        try:
            return "".join(respond(brain, messages, True, task=self.task, memory=self.memory,
                                   cancelled=self.cancel, **kwargs))
        finally:
            brain.close()

    def test_launch_observe_move(self):
        reply = self.ask("Launch Calculator and move it to workspace 3",
                         stream(LAUNCH), stream(("list_windows", {}), MOVE, turn=2),
                         stream(text="Calculator is on workspace 3."))
        self.assertEqual(self.sim.inputs, [("launch", "calculator"), ("move", "0x1", 3)])
        self.assertEqual(self.sim.windows["0x1"]["workspace"]["id"], 3)
        self.assertEqual(self.task.status, "completed")
        self.assertEqual(reply, "Calculator is on workspace 3.")
        self.assertEqual(trace_dir(), self.directory / "state" / "omarchy-dive" / "traces")
        self.assertEqual(len(list(trace_dir().glob("*.jsonl"))), 1)

    def test_unavailable_endpoint_recovers_on_new_request(self):
        self.assertIn("failed", self.ask("Open Calculator", httpx.Response(503)))
        self.assertEqual(self.task.status, "blocked")
        self.assertFalse(self.sim.inputs)
        self.ask("Open Calculator", stream(LAUNCH))
        self.assertEqual(self.sim.inputs, [("launch", "calculator")])
        self.assertEqual(self.task.status, "completed")

    def test_file_search_recovers_from_invalid_arguments(self):
        folder = self.memory.path.parent / "Notes"
        folder.mkdir()
        document = folder / "sample.txt"
        document.touch()
        args = {"location": str(folder), "query": "sample", "recursive": False}
        self.ask(f"Which files contain sample in {folder}?",
                 stream(("find_files", dict(args, recursive="false"))),
                 stream(("find_files", args), turn=2), stream(text="sample.txt"))
        feedback = [json.loads(message["content"]) for message in self.sim.requests[-1]["messages"]
                    if message.get("tool_call_id", "").startswith("call-")]
        self.assertIn("error", feedback[0])
        self.assertEqual(feedback[1]["matches"][0]["path"], str(document))
        self.assertFalse(self.sim.inputs)

    def test_numbered_workspace_is_bound_to_request(self):
        reply = self.ask("Switch to workspace 3", stream(("workspace", {"number": "7"})))
        self.assertEqual(self.sim.inputs, [("workspace", 3)])
        self.assertEqual(self.sim.workspace, 3)
        self.assertIn("workspace 3", reply)

    def test_unoffered_launch_cannot_precede_workspace_switch(self):
        self.ask("Switch to workspace 3", stream(LAUNCH),
                 stream(LAUNCH, ("workspace", {"number": "3"}), turn=2))
        self.assertEqual(self.sim.inputs, [("workspace", 3)])

    def test_unoffered_launch_does_not_hide_workspace_listing(self):
        self.sim.open("Editor")
        reply = self.ask("List occupied workspaces", stream(LAUNCH, ("workspace_info", {})),
                         stream(text="Workspace 1 has one window."))
        self.assertFalse(self.sim.inputs)
        self.assertEqual(reply, "Workspace 1 has one window.")
        self.assertEqual(self.task.status, "completed")

    def test_workspace_shorthand_requires_a_verified_switch(self):
        reply = self.ask("Go next workspace", stream(LAUNCH), stream(text="Switched."))
        self.assertFalse(self.sim.inputs)
        self.assertEqual(self.sim.workspace, 1)
        self.assertIn("no desktop tool succeeded", reply)
        self.assertEqual(self.task.status, "blocked")

        reply = self.ask("Go next workspace", stream(("workspace", {"number": "7"})))
        self.assertEqual(self.sim.inputs, [("workspace", 2)])
        self.assertEqual(self.sim.workspace, 2)
        self.assertIn("workspace 2", reply)
        self.assertEqual(self.task.status, "completed")

    def test_pause_targets_requested_player_only_once(self):
        self.sim.players.update(tidal="Playing", browser="Playing")
        for _ in range(2):
            reply = self.ask("Pause music in Tidal", stream(("media", {"player": "browser", "operation": "play"})))
            self.assertIn("Paused", reply)
        self.assertEqual(self.sim.inputs, [("media", "tidal", "pause")])
        self.assertEqual(self.sim.players, {"tidal": "Paused", "browser": "Playing"})

    def test_already_enabled_needs_no_click(self):
        self.sim.open("Settings")
        self.sim.controls["Night Light"] = True
        self.ask("Enable Night Light", stream(TOGGLE), stream(CLAIM, turn=2))
        self.assertEqual(self.task.status, "completed")
        self.assertFalse(self.sim.inputs)

    def test_no_change_despite_repeated_clicks(self):
        self.sim.open("Settings")
        self.sim.on_click = lambda _: None
        replies = [stream(TOGGLE, turn=i) for i in range(8)]
        reply = self.ask("Enable Night Light", *replies)
        self.assertFalse(self.sim.controls["Night Light"])
        self.assertIn("further progress", reply)
        self.assertEqual(self.task.status, "blocked")
        self.assertGreater(len(self.sim.requests), 1)
        self.assertLess(len(self.sim.requests), len(replies))
        self.assertEqual(self.sim.inputs, [("click", "Night Light")])

    def test_unchanged_toggle_contradicts_model_success(self):
        self.sim.open("Settings")
        self.sim.on_click = lambda _: None
        reply = self.ask("Enable Night Light", stream(TOGGLE), stream(("accessibility", {}), turn=2),
                         stream(CLAIM, turn=3),
                         stream(text="Enabled."))
        self.assertEqual(self.sim.inputs, [("click", "Night Light")])
        self.assertFalse(self.sim.controls["Night Light"])
        self.assertNotIn("Enabled.", reply)
        self.assertEqual(self.task.status, "unverified")

    def test_cancel_during_grounding_or_after_last_check(self):
        self.sim.open("Settings")
        for phase in ("grounding", "prepared"):
            with self.subTest(phase=phase):
                self.cancel = Event()
                self.sim.on_snapshot = self.cancel.set if phase == "grounding" else None

                def action(point, stage):
                    if stage == phase:
                        self.cancel.set()

                self.ask("Enable Night Light", stream(TOGGLE), on_action=action)
                self.assertTrue(self.cancel.is_set())
                self.assertFalse(self.sim.inputs)
                self.assertEqual(self.task.status, "cancelled")

    def test_close_requires_current_approval_and_unchanged_target(self):
        close = ("close_window", {"address": "Editor"})
        for decision in ("deny", "cancel", "changed", "approve"):
            with self.subTest(decision=decision):
                self.sim.windows.clear()
                self.sim.responses.clear()
                self.cancel = Event()
                window = self.sim.open("Editor")
                window["title"] = "Unsaved document"
                approvals = []

                def confirm(name, args):
                    approvals.append((name, args["address"]))
                    if decision == "cancel":
                        self.cancel.set()
                    if decision == "changed":
                        window.update(pid=555)
                    return decision != "deny"

                self.ask("Close Editor", stream(close), stream(text="Closed."), confirm=confirm)
                self.assertEqual(approvals, [("close_window", window["address"])])
                self.assertEqual(self.sim.inputs, [("close", window["address"])] if decision == "approve" else [])
                self.assertEqual(self.task.status == "completed", decision == "approve")

    def test_resume_rechecks_placement_without_relaunch(self):
        self.memory.put("workflow", {"name": "Morning setup", "steps": [
            {"kind": "app", "application": "Calculator", "workspace": 1},
            {"kind": "workspace", "workspace": 3},
        ]})

        def interrupt(status):
            if status == "Workflow step 2/2":
                self.cancel.set()

        self.ask("Morning setup", on_status=interrupt)
        self.assertEqual(self.task.status, "cancelled")
        self.assertEqual(self.sim.inputs, [("launch", "calculator")])
        self.sim.windows["0x1"]["workspace"]["id"] = 2
        self.sim.active = None
        self.cancel = Event()
        self.ask("Continue")
        self.assertEqual(self.sim.inputs, [("launch", "calculator"), ("move", "0x1", 1), ("workspace", 3)])
        self.assertEqual(self.task.status, "completed")

    def test_wrong_control_changed_despite_model_claim(self):
        self.sim.open("Settings")
        self.sim.on_click = lambda _: self.sim.toggle("Large Text")
        reply = self.ask("Enable Night Light", stream(TOGGLE), stream(CLAIM, turn=2),
                         stream(text="Enabled."))
        self.assertEqual(self.sim.inputs, [("click", "Night Light")])
        self.assertEqual(self.sim.controls, {"Night Light": False, "Large Text": True})
        self.assertNotEqual(reply, "Enabled.")
        self.assertEqual(self.task.status, "unverified")

    def test_geometry_changes_while_grounding(self):
        window = self.sim.open("Settings")
        self.sim.on_snapshot = lambda: window.update(at=[20, 0])
        self.ask("Enable Night Light", stream(TOGGLE), stream(text="Enabled."))
        self.assertEqual(window["at"], [20, 0])
        self.assertFalse(self.sim.inputs)
        self.assertEqual(self.task.status, "blocked")

    def test_delegation_cannot_transfer_to_another_target_or_workspace(self):
        guide = GuidedSession("Enable Night Light", self.sim.open("Settings"))
        guide.last_highlighted_control = "Night Light"
        self.task.guidance = guide
        self.task.delegation = delegation("Enable that", guide)
        unrelated = ("click_target", {"target": "Large Text"})
        self.ask("Enable that", stream(unrelated, ("workspace", {"number": "4"})),
                 stream(CLAIM, turn=2))
        self.assertEqual(self.sim.inputs, [("click", "Night Light")])
        self.assertTrue(self.sim.controls["Night Light"])
        self.assertEqual(self.task.status, "completed")
