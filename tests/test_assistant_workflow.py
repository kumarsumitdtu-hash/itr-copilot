"""Tests the Claude workflow wiring with a fake client (no API calls, no key needed)."""

import json
from types import SimpleNamespace

from itr_copilot.assistant import ClaudeAssistant, run_tools


class FakeMessages:
    def __init__(self):
        self.calls = []

    def create(self, **kw):
        self.calls.append(kw)
        if "format" in kw.get("output_config", {}):  # step 1: router/extractor
            payload = {"intent": "regime_comparison", "needs_expert": False,
                       "profile": {"salary": 1500000, "sec_80c": 150000, "age": None},
                       "sip": {"monthly": None, "annual_return_pct": None, "years": None},
                       "elss_amount": None}
            text = json.dumps(payload)
        else:  # step 3: answer
            assert "CALCULATOR JSON" in kw["messages"][0]["content"]
            assert "Rs 97,500" in kw["messages"][0]["content"]  # pre-formatted figures reach the model
            text = "The new regime is cheaper: Rs 97,500 vs more under old. [kb:regime-choice] [kb:made-up]"
        return SimpleNamespace(stop_reason="end_turn", content=[SimpleNamespace(type="text", text=text)])


def make_bot():
    fake = FakeMessages()
    client = SimpleNamespace(beta=SimpleNamespace(messages=fake))
    bot = ClaudeAssistant.__new__(ClaudeAssistant)
    bot.client, bot.model = client, "claude-opus-5-5"
    return bot, fake


def test_workflow_routes_computes_and_grounds():
    bot, fake = make_bot()
    ans = bot.answer("Salary 15 lakh, 80C 1.5 lakh. Old or new?")
    assert ans.intent == "regime_comparison"
    assert ans.calc["recommended"] == "new"
    assert "regime-choice" in ans.citations
    assert len(fake.calls) == 2
    assert all(c["model"] == "claude-opus-5-5" for c in fake.calls)


def test_fabricated_citation_is_caught_by_grader():
    from evals.graders import grade_citations
    bot, _ = make_bot()
    ans = bot.answer("Salary 15 lakh. Old or new?")
    assert grade_citations({"must_cite": ["regime-choice"]}, ans) is False  # [kb:made-up] is not in the KB


def test_run_tools_sip_needs_all_inputs():
    assert run_tools("sip_projection", {}, {"monthly": 5000, "annual_return_pct": None, "years": 5}, None) is None
