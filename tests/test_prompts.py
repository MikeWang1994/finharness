from pathlib import Path

from finharness import config as cfg
from finharness.prompts import PROMPT_VERSION, render_prompt

ROOT = Path(__file__).resolve().parent.parent
FIXTURE = ROOT / "tests" / "fixtures" / "questions.mini.yaml"


def _questions():
    return cfg.load_questions(FIXTURE)


def test_prompt_version_constant():
    assert PROMPT_VERSION == "p1"


def test_render_is_deterministic():
    questions = _questions()
    q = questions["M01"]
    first, h1 = render_prompt("full_text", q, "2026-12-27")
    second, h2 = render_prompt("full_text", q, "2026-12-27")
    assert first == second
    assert h1 == h2
    assert len(h1) == 64


def test_groups_use_different_materials():
    questions = _questions()
    q = questions["M01"]

    closed, _ = render_prompt("closed_book", q)
    full, _ = render_prompt("full_text", q)
    snippet, _ = render_prompt("evidence_snippet", q)
    adv, _ = render_prompt("adversarial", q)

    assert "参考全文" not in closed
    assert "示例账户的登记与变更" in full
    assert "证据片段" in snippet
    # Adversarial group uses the variant question.
    assert "注销事项" in adv
    assert "登记与变更" not in adv


def test_group_hashes_differ_for_same_question():
    questions = _questions()
    q = questions["M01"]
    hashes = {render_prompt(g, q)[1] for g in cfg.GROUPS}
    assert len(hashes) == 4


def test_instruction_present_in_every_group():
    questions = _questions()
    for q in questions.values():
        for group in cfg.GROUPS:
            prompt, _ = render_prompt(group, q, "2026-12-27")
            assert "先给结论" in prompt
            assert "引用" in prompt
