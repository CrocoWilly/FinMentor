"""Prompt assembly: system + profile personalization + recent history + current question."""

from dataclasses import dataclass

from app.service.prompt import build_messages


@dataclass
class _Profile:
    experience_level: str
    learning_goal: str
    preferred_style: str


@dataclass
class _Msg:
    role: str
    content: str


def _chunk(content: str):
    """A RetrievedChunk with only the field the prompt reads filled in."""
    import uuid

    from app.service.retrieval_service import RetrievedChunk

    return RetrievedChunk(
        chunk_id=uuid.uuid4(),
        document_id=uuid.uuid4(),
        document_title="債券的基本概念",
        source_type="pdf",
        chunk_type="text",
        page_start=10,
        page_end=12,
        section_title=None,
        content=content,
        similarity=0.8,
    )


def test_shape_system_history_current():
    history = [_Msg("user", "什麼是 ETF?"), _Msg("assistant", "ETF 是...")]
    msgs = build_messages(None, history, "那它跟股票差在哪?")
    assert msgs[0].role == "system"
    assert [m.role for m in msgs] == ["system", "user", "assistant", "user"]
    assert msgs[-1].content == "那它跟股票差在哪?"


def test_profile_is_injected_into_system_prompt():
    profile = _Profile("beginner", "investment_basics", "real_life_examples")
    msgs = build_messages(profile, [], "什麼是複利?")
    assert "beginner" in msgs[0].content
    assert "investment_basics" in msgs[0].content


def test_no_profile_still_valid():
    msgs = build_messages(None, [], "什麼是複利?")
    assert msgs[0].role == "system"
    assert msgs[-1].content == "什麼是複利?"


def test_chunks_are_appended_to_the_system_prompt():
    from app.service.prompt import REFERENCE_HEADER

    msgs = build_messages(
        None, [], "債券的存續期間是什麼?", chunks=[_chunk("存續期間衡量利率敏感度。")]
    )
    assert REFERENCE_HEADER in msgs[0].content
    assert "存續期間衡量利率敏感度。" in msgs[0].content
    # The question stays the last message: models attend most strongly to it.
    assert msgs[-1].role == "user"
    assert msgs[-1].content == "債券的存續期間是什麼?"


def test_chunks_do_not_leak_into_the_user_message():
    msgs = build_messages(None, [], "問題", chunks=[_chunk("教材內容")])
    assert "教材內容" not in msgs[-1].content


def test_passages_keep_retrieval_order():
    msgs = build_messages(
        None, [], "問題", chunks=[_chunk("第一段"), _chunk("第二段"), _chunk("第三段")]
    )
    system = msgs[0].content
    assert system.index("第一段") < system.index("第二段") < system.index("第三段")


def test_passages_carry_no_citation_numbers():
    # The passages used to be labelled [1] [2] [3]. Nothing renders those numbers to the
    # student, so the model echoed "對應課程教材 [1]" into answers where [1] pointed at
    # nothing. A number the model never sees is a number it cannot cite.
    msgs = build_messages(None, [], "問題", chunks=[_chunk("第一段"), _chunk("第二段")])
    system = msgs[0].content
    assert "[1]" not in system
    assert "[2]" not in system


def test_the_instruction_forbids_naming_a_source_at_all():
    # Removing the [1] labels stopped the model echoing a number and it invented a source
    # name instead: "我從 [投資基礎教材] 的「價值與成長股票差異」部分直接整理出來" — no such
    # document or section exists. Forbidding only numbers and page numbers was obeyed to the
    # letter and missed the point, so the instruction names every form.
    msgs = build_messages(None, [], "問題", chunks=[_chunk("教材內容")])
    system = msgs[0].content
    assert "來源會另外顯示" in system
    for form in ("編號", "頁碼", "教材名稱", "章節名稱"):
        assert form in system


def test_output_is_byte_identical_without_chunks():
    # The core zero-regression guarantee: the no-retrieval path is exactly Epic 4's
    # prompt, so the already-verified behaviour cannot drift.
    profile = _Profile("beginner", "investment_basics", "real_life_examples")
    history = [_Msg("user", "什麼是 ETF?"), _Msg("assistant", "ETF 是...")]
    without = build_messages(profile, history, "那債券呢?")
    explicit_none = build_messages(profile, history, "那債券呢?", chunks=None)
    empty_list = build_messages(profile, history, "那債券呢?", chunks=[])
    assert without == explicit_none == empty_list
    assert all("參考教材" not in m.content for m in without)


def test_the_instruction_forbids_inventing_material():
    # The model must not attribute a general-knowledge answer to the course material.
    msgs = build_messages(None, [], "問題", chunks=[_chunk("教材內容")])
    assert "不要編造教材內容" in msgs[0].content


def test_profile_and_chunks_coexist():
    profile = _Profile("beginner", "investment_basics", "real_life_examples")
    msgs = build_messages(profile, [], "問題", chunks=[_chunk("教材內容")])
    assert "beginner" in msgs[0].content
    assert "教材內容" in msgs[0].content


def test_the_instruction_pins_numeric_examples_to_the_material():
    # Observed twice on the real corpus: the material supplied correct worked arithmetic
    # (80/1231.15 = 6.498% on page 30) and the model invented its own instead — a bond
    # falling to 500, a 10% yield "becoming 12%" when the arithmetic gives 37.5%. Nothing
    # in the prompt constrained numbers; "不要編造教材內容" reads as being about claims.
    msgs = build_messages(None, [], "問題", chunks=[_chunk("教材內容")])
    assert "具體數字" in msgs[0].content
    assert "不要自己編造金額或百分比" in msgs[0].content


def test_the_numeric_constraint_is_absent_without_chunks():
    # The no-retrieval path stays byte-identical to Epic 4 (see the test above). The
    # constraint's whole argument is that correct numbers are already in context, which is
    # only true when chunks were retrieved.
    msgs = build_messages(None, [], "問題")
    assert "具體數字" not in msgs[0].content
