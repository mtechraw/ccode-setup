import asyncio
import json
import sys
import tempfile
import unittest
from pathlib import Path

EXTRAS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(EXTRAS))
from codex_router import ASTRA, LUNA, SOL, Router, helper_args, prompt


def request(text="a private question", thread="t", model="configured"):
    return dict(id=42, method="turn/start", params=dict(
        threadId=thread, input=[dict(type="text", text=text)],
        model=model, collaborationMode=dict(mode="default", settings=dict(model=model))))


class Routing(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.out, self.ui, self.ratings = [], [], []
        self.label = "small"

        async def rate(text, answer):
            self.ratings.append(text)
            return self.label

        self.r = Router(self.root, self.root, rate, self.out.append, self.ui.append)
        self.r.models = {LUNA, SOL, ASTRA}
        self.start()

    def start(self, method="thread/start"):
        self.r.client(dict(method=method, id=1, params={}))
        self.r.server(dict(id=1, result=dict(thread=dict(id="t", sessionId="s", turns=[]),
                                             model="configured", reasoningEffort="medium")))

    async def ask(self, text="a private question"):
        self.r.client(request(text))
        await asyncio.sleep(.01)
        return self.out[-1]["params"]["model"]

    def event(self, method, **params):
        self.r.server(dict(method=method, params=dict(threadId="t", **params)))

    def finish(self, answer="ok"):
        self.r.server(dict(id=42, result=dict(turn=dict(id="a"))))
        self.event("item/completed", item=dict(type="agentMessage", text=answer))
        self.event("turn/completed", turn=dict(status="completed", id="a"))

    async def test_sizes_and_cache(self):
        self.assertEqual(await self.ask(), LUNA)
        self.assertEqual(self.out[-1]["params"]["collaborationMode"]["settings"]["model"], LUNA)
        self.finish()
        self.label = "normal"
        self.assertEqual(await self.ask(), SOL)
        self.finish()
        self.label = "normal-or-complex"
        self.assertEqual(await self.ask(), ASTRA)
        self.finish()
        self.label = "small"
        self.assertEqual(await self.ask(), ASTRA)
        self.assertEqual(len(self.ratings), 3)
        self.assertNotIn("private question", (self.root / "models.json").read_text())

    async def test_documented_labels_and_dashboard_reasons(self):
        for label, model in (("small", LUNA), ("small-or-normal", SOL), ("normal", SOL),
                             ("normal-or-complex", ASTRA), ("complex", ASTRA)):
            with self.subTest(label=label):
                self.start()
                self.label = label
                self.assertEqual(await self.ask(), model)
                row = json.loads((self.root / "models.json").read_text())[0]
                effort = {LUNA: "low", SOL: "medium", ASTRA: "high"}[model]
                self.assertEqual(row["effort"], effort)
                self.assertEqual(self.out[-1]["params"]["effort"], effort)
                self.assertEqual(self.out[-1]["params"]["collaborationMode"]["settings"]["reasoning_effort"], effort)
                self.assertEqual((row["model"], row["reason"]), (model, label.replace("-", " ")))
                self.finish()

    async def test_missing_classifier_skips_rating_and_uses_configured_model(self):
        self.r.models.remove(LUNA)
        self.assertEqual(await self.ask(), "configured")
        self.assertFalse(self.ratings)
        self.assertEqual(self.r.chats["t"].reason, "configured fallback")

    async def test_context_limit_is_strictly_above_90000(self):
        chat = self.r.chats["t"]
        chat.previous, chat.context = SOL, 90000
        self.assertEqual(await self.ask(), LUNA)

    async def test_fork_and_compaction(self):
        self.start("thread/fork")
        self.assertEqual(await self.ask(), ASTRA)
        self.finish()
        self.assertFalse(self.ratings)
        self.event("item/completed", item=dict(type="contextCompaction"))
        self.assertEqual(await self.ask(), LUNA)
        self.assertEqual(len(self.ratings), 1)

    async def test_astra_timer_expires_after_one_hour(self):
        from unittest.mock import patch
        self.label = "complex"
        self.assertEqual(await self.ask(), ASTRA)
        with patch("codex_router.time") as clock:
            clock.monotonic.return_value = 100
            clock.time.return_value = 100
            self.finish()
            chat = self.r.chats["t"]
            self.label = "small"
            clock.monotonic.return_value = 3699
            self.assertEqual(await self.r.choose(chat, "lookup"), (ASTRA, "Astra already loaded"))
            clock.monotonic.return_value = 3700
            self.assertEqual(await self.r.choose(chat, "lookup"), (LUNA, "small"))

    async def test_go_ahead(self):
        await self.ask()
        self.finish()
        self.assertEqual(await self.ask("Go on!"), LUNA)
        self.finish("Approve the plan?")
        self.assertEqual(await self.ask("yes"), ASTRA)
        self.assertEqual(len(self.ratings), 1)

    async def test_long_chat(self):
        self.label = "normal"
        await self.ask()
        self.event("thread/tokenUsage/updated", tokenUsage=dict(last=dict(totalTokens=90001),
                                                               total=dict(totalTokens=120000)))
        self.finish()
        self.label = "small"
        self.assertEqual(await self.ask(), SOL)

    async def test_long_astra_chat_is_not_rated(self):
        c = self.r.chats["t"]
        c.previous, c.context = ASTRA, 90001
        self.assertEqual(await self.ask(), ASTRA)
        self.assertFalse(self.ratings)

    async def test_resumed(self):
        self.start("thread/resume")
        self.assertEqual(await self.ask(), ASTRA)
        self.assertFalse(self.ratings)

    async def test_pins_and_mentor(self):
        (self.root / "s.json").touch()
        self.assertEqual(await self.ask(), "configured")
        self.finish()
        (self.root / "s.json").unlink()
        self.r.client(dict(method="thread/settings/update", id=3, params=dict(threadId="t", model=SOL)))
        self.r.client(request(model=SOL))
        self.assertEqual(self.out[-1]["params"]["model"], SOL)
        self.assertFalse(self.ratings)

    async def test_mid_turn_and_other_threads(self):
        await self.ask()
        self.r.server(dict(id=42, result=dict(turn=dict(id="a"))))
        for msg in [request(thread="title"), request(), dict(method="turn/steer", params=dict(threadId="t"))]:
            self.r.client(msg)
            self.assertEqual(self.out[-1], msg)
        self.assertEqual(len(self.ratings), 1)

    async def test_missing_and_failed_model(self):
        self.r.models.remove(SOL)
        self.label = "normal"
        self.assertEqual(await self.ask(), "configured")
        self.finish()
        self.label = "small"
        self.assertEqual(await self.ask(), LUNA)
        self.r.server(dict(id=42, error=dict(message="model unavailable")))
        self.assertEqual(self.out[-1]["params"]["model"], "configured")
        self.assertEqual(self.ui[-1]["method"], "warning")

    async def test_interrupt_during_rating(self):
        async def stubborn(*_):  # Python before 3.12 can lose a cancellation that races with the answer
            try:
                await asyncio.sleep(10)
            except asyncio.CancelledError:
                return "small"

        for self.r.rate in (lambda *_: asyncio.sleep(10), stubborn):
            self.r.client(request())
            await asyncio.sleep(.01)
            turn = self.screen_turn()
            self.r.client(dict(id=2, method="turn/interrupt", params=dict(threadId="t", turnId=turn)))
            await asyncio.sleep(.01)
            self.assertFalse(any(m["method"] in ("turn/start", "turn/interrupt") for m in self.out))
            self.assertEqual(self.ui[-2], dict(id=2, result={}))
            self.assertEqual((self.ui[-1]["method"], self.ui[-1]["params"]["turn"]["id"],
                              self.ui[-1]["params"]["turn"]["status"]), ("turn/completed", turn, "interrupted"))

    def screen_turn(self):
        """The turn the screen was told about; without one it cannot send an interrupt."""
        answer = next(m for m in reversed(self.ui) if m.get("id") == 42)
        started = next(m for m in reversed(self.ui) if m.get("method") == "turn/started")
        self.assertEqual(answer["result"]["turn"]["id"], started["params"]["turn"]["id"])
        return answer["result"]["turn"]["id"]

    async def test_the_screen_keeps_one_turn_id(self):
        await self.ask()
        turn, shown = self.screen_turn(), len(self.ui)
        self.r.server(dict(id=42, result=dict(turn=dict(id="real"))))
        self.event("turn/started", turn=dict(id="real", status="inProgress"))
        self.assertEqual(len(self.ui), shown)
        self.event("item/started", turnId="real", item=dict(type="reasoning"))
        self.assertEqual(self.ui[-1]["params"]["turnId"], turn)
        self.r.client(dict(id=4, method="turn/steer", params=dict(threadId="t", expectedTurnId=turn)))
        self.assertEqual(self.out[-1]["params"]["expectedTurnId"], "real")
        self.r.server(dict(id=4, result=dict(turnId="real")))
        self.assertEqual(self.ui[-1], dict(id=4, result=dict(turnId=turn)))
        self.r.client(dict(id=3, method="turn/interrupt", params=dict(threadId="t", turnId=turn)))
        self.assertEqual(self.out[-1]["params"]["turnId"], "real")
        self.event("turn/completed", turn=dict(id="real", status="interrupted"))
        self.assertEqual(self.ui[-1]["params"]["turn"]["id"], turn)
        self.assertFalse(self.r.chats["t"].working)

    async def test_esc_between_rating_and_start_reaches_the_server(self):
        await self.ask()
        turn = self.screen_turn()
        self.r.client(dict(id=3, method="turn/interrupt", params=dict(threadId="t", turnId=turn)))
        self.assertEqual(self.out[-1]["method"], "turn/start")
        self.r.server(dict(id=42, result=dict(turn=dict(id="real"))))
        self.assertEqual((self.out[-1]["method"], self.out[-1]["params"]["turnId"]), ("turn/interrupt", "real"))

    async def test_a_turn_that_cannot_start_ends_on_the_screen(self):
        await self.ask()
        turn = self.screen_turn()
        self.r.server(dict(id=42, error=dict(code=1, message="no such directory")))
        self.assertEqual(self.ui[-1]["params"]["turn"]["id"], turn)
        self.assertEqual(self.ui[-1]["params"]["turn"]["status"], "failed")
        self.assertIn("no such directory", json.dumps(self.ui[-2]))
        self.assertFalse(self.r.chats["t"].working)

    async def test_timeout(self):
        self.r.timeout = .001
        self.r.rate = lambda *_: asyncio.sleep(10)
        self.assertEqual(await self.ask(), ASTRA)

    async def test_failed_turn_retry_once_without_side_effects(self):
        await self.ask()
        self.r.server(dict(id=42, result=dict(turn=dict(id="a"))))
        failed = dict(id="a", status="failed", error=dict(codexErrorInfo="modelNotFound"))
        self.event("turn/completed", turn=failed)
        retry = self.out[-1]
        self.assertNotEqual(retry["id"], 42)
        self.assertEqual(retry["params"]["model"], "configured")
        self.r.server(dict(id=retry["id"], result={}))
        before = len(self.out)
        self.event("turn/completed", turn=failed)
        self.assertEqual(len(self.out), before)
        await self.ask()
        self.event("item/started", item=dict(type="commandExecution"))
        before = len(self.out)
        self.event("turn/completed", turn=failed)
        self.assertEqual(len(self.out), before)

    async def test_approval_and_unsolicited_messages_unchanged(self):
        await self.ask()
        msg = dict(id=42, method="item/commandExecution/requestApproval", params=dict(threadId="t"))
        self.r.server(msg)
        self.assertIs(self.ui[-1], msg)
        response = dict(id=42, result=dict(decision="cancel"))
        self.r.client(response)
        self.assertIs(self.out[-1], response)

    async def test_cancelled_approval_prevents_fallback_replay(self):
        self.assertEqual(await self.ask(), LUNA)
        screen_id = self.screen_turn()
        self.r.server(dict(id=42, result=dict(turn=dict(id="a"))))
        approval = dict(id=73, method="item/commandExecution/requestApproval",
                        params=dict(threadId="t", turnId="a"))
        self.r.server(approval)
        self.assertEqual(self.ui[-1], dict(approval, params=dict(threadId="t", turnId=screen_id)))
        cancel = dict(id=73, result=dict(decision="cancel"))
        before = len(self.out)
        self.r.client(cancel)
        self.event("turn/completed", turn=dict(id="a", status="failed",
                                               error=dict(codexErrorInfo="modelNotFound")))
        self.assertEqual(self.out[before:], [cancel])

    def test_live_board_without_session_log(self):
        self.event("thread/tokenUsage/updated", tokenUsage=dict(
            last=dict(totalTokens=45), total=dict(totalTokens=70), modelContextWindow=100))
        self.event("account/rateLimits/updated", rateLimits=dict(
            primary=dict(usedPercent=21, windowDurationMins=300, resetsAt=3000), planType="private"))
        self.event("account/rateLimits/updated", rateLimits=dict(
            secondary=dict(usedPercent=9, windowDurationMins=10080)))
        self.event("item/completed", item=dict(type="subAgentActivity", kind="started",
                   agentThreadId="one", reasoningEffort="high", model=SOL, agentPath="private"))
        self.event("item/completed", item=dict(type="subAgentActivity", kind="completed", agentThreadId="one"))
        raw = (self.root / "models.json").read_text()
        self.assertNotIn("private", raw)
        main, child, *_ = json.loads(raw)
        self.assertEqual(main["context"], dict(tokens=45, window=100))
        self.assertEqual(main["limits"]["primary"]["resets_at"], 3000)
        self.assertEqual(main["limits"]["secondary"]["used_percent"], 9)
        self.assertEqual((child["status"], child["effort"]), ("completed", "high"))

    def test_children(self):
        for role, name in zip(("quick", "builder", "expert"), (LUNA, SOL, ASTRA)):
            source = dict(subAgent=dict(thread_spawn=dict(parent_thread_id="t", agent_role=role)))
            self.event("thread/started", thread=dict(id=role, model=name, source=source))
        rows = json.loads((self.root / "models.json").read_text())
        self.assertEqual([r["reason"] for r in rows if r["role"]=="sub" and r["working"]],
                         ["quick helper", "builder helper", "expert helper"])

    async def test_no_retry_after_interrupt(self):
        await self.ask()
        self.r.client(dict(id=3, method="turn/interrupt", params=dict(threadId="t")))
        before = len(self.out)
        self.event("turn/completed", turn=dict(status="interrupted"))
        self.assertEqual(len(self.out), before)

    async def test_unrelated_hidden_turn(self):
        msg = request()
        msg["params"]["turnTrigger"] = "background"
        self.r.client(msg)
        self.assertIs(self.out[-1], msg)

    def test_agent_metadata_is_private(self):
        self.event("item/completed", item=dict(type="subAgentActivity", kind="started",
                                                model=SOL, agentThreadId="builder-1"))
        lookup = self.out[-1]
        self.assertEqual(lookup["method"], "thread/read")
        before = len(self.ui)
        self.r.server(dict(id=lookup["id"], result=dict(thread=dict(model=SOL, agentRole="builder",
                                                                    preview="secret text"))))
        self.assertEqual(len(self.ui), before)
        data = (self.root / "models.json").read_text()
        self.assertNotIn("secret", data)
        self.assertIn("builder helper", data)

    async def test_sticky_downgrade_and_supported_effort(self):
        self.r.client(dict(method="model/list", id=7, params={}))
        self.r.server(dict(id=7, result=dict(data=[dict(id=LUNA, supportedReasoningEfforts=[
            dict(reasoningEffort="low")], defaultReasoningEffort="low")])))
        self.r.client(request(model=ASTRA))
        await asyncio.sleep(.01)
        self.assertEqual(self.out[-1]["params"]["model"], LUNA)
        self.assertEqual(self.out[-1]["params"]["effort"], "low")

    async def test_restore_manual_mode_after_rating_begins(self):
        self.r.rate = lambda *_: asyncio.sleep(.02, result="small")
        self.r.client(request())
        self.r.client(dict(method="thread/settings/update", id=3, params=dict(threadId="t", model=SOL)))
        await asyncio.sleep(.04)
        self.assertEqual(self.out[-1]["params"]["model"], SOL)

    def test_resumed_usage_is_not_billed_to_new_session(self):
        self.start("thread/resume")
        self.event("thread/tokenUsage/updated", tokenUsage=dict(last=dict(totalTokens=95000),
                                                               total=dict(totalTokens=250000)))
        self.assertEqual(self.r.chats["t"].context, 95000)
        self.assertFalse(self.r.chats["t"].tokens)

    async def test_old_model_totals_visible_during_helper(self):
        await self.ask()
        self.event("thread/tokenUsage/updated", tokenUsage=dict(last=dict(totalTokens=50),
                                                               total=dict(totalTokens=50)))
        self.finish()
        self.label = "complex"
        await self.ask()
        self.r.child("t", "abc", LUNA, "quick", True)
        rows = json.loads((self.root / "models.json").read_text())
        self.assertTrue(any(r["model"] == LUNA and r["tokens"] == 50 for r in rows))

    async def test_followup_during_rating_preserves_order(self):
        first = request("first")
        second = request("second")
        second["id"] = 43
        self.r.client(first)
        self.r.client(second)
        await asyncio.sleep(.02)
        self.assertEqual(self.out[-1], first)
        self.r.server(dict(id=42, result=dict(turn=dict(id="a"))))
        self.assertEqual(self.out[-2:], [first, second])
        self.assertEqual(self.ratings, ["first"])

    async def test_mentor_and_pin_pass_through_on_error(self):
        (self.root / "t.json").touch()
        await self.ask()
        self.r.server(dict(id=42, error=dict(message="model unavailable")))
        self.assertFalse(self.r.chats["t"].working)
        self.assertFalse(self.ratings)

    async def test_bad_reply(self):
        self.label = ["normal"]
        self.assertEqual(await self.ask(), ASTRA)

    def test_helpers(self):
        args = " ".join(helper_args(self.root))
        self.assertIn("max_concurrent_threads_per_session=3", args)
        for role, model in zip(("quick", "builder", "expert"), (LUNA, SOL, ASTRA)):
            self.assertIn(model, (self.root / (role + ".toml")).read_text())

    def test_read_only_roles_keep_sandbox_on_model_fallback(self):
        for available in (None, set()):
            helper_args(self.root, available, "configured")
            for role in ("quick", "explorer", "reviewer", "researcher", "sweep"):
                with self.subTest(role=role, available=available):
                    lines = (self.root / (role + ".toml")).read_text().splitlines()
                    self.assertIn('sandbox_mode = "read-only"', lines)

    def test_prompt(self):
        data = json.loads(prompt("first" + "x"*5000 + "last", "a"*2000))
        self.assertTrue(data["request"].startswith("first"))
        self.assertTrue(data["request"].endswith("last"))
        self.assertLess(len(data["request"]), 4050)
        self.assertEqual(len(data["last_answer"]), 1000)


if __name__ == "__main__":
    unittest.main()
