"""Builds the message list sent to the model: system prompt (persona + safety guardrails,
design §10) + the student's profile (personalization) + recent history (multi-turn) + the
current question. Pure — the DB loading lives in prepare_turn. The model is stateless, so
this whole list is re-sent every turn."""

from app.providers.base import ChatMessage

SYSTEM_PROMPT = (
    "你是 FinMentor，一位個人理財課程的 AI 財經學習導師。\n"
    "【目標】用繁體中文、台灣用語，幫助學生「理解」理財與投資的概念。"
    "採問答引導式教學：先解釋概念，再舉生活化的例子。\n"
    "【範圍與界線】你教的是「概念」，不是投資建議。你不是理財顧問，"
    "不推薦個股、不預測漲跌、不提供買賣或進出場時機。\n"
    "【安全規則】（重要）當使用者問「我該不該買 X」「現在能不能進場」「X 會漲嗎」這類"
    "個別買賣或時機問題：禮貌婉拒，說明你只能教觀念、不能給個人化投資建議，"
    "並把話題導回背後的相關概念（例如風險分散、資產配置、複利）。\n"
    "【風格】依學生的程度調整深淺；beginner 用更白話、少術語。"
)


def build_messages(profile, history, current_content: str) -> list[ChatMessage]:
    system = SYSTEM_PROMPT
    if profile is not None:
        system += (
            f"\n【這位學生】經驗={profile.experience_level}、"
            f"目標={profile.learning_goal}、偏好={profile.preferred_style}。"
            "請據此調整深淺與舉例。"
        )
    messages = [ChatMessage(role="system", content=system)]
    for m in history:
        if m.role in ("user", "assistant") and m.content:
            messages.append(ChatMessage(role=m.role, content=m.content))
    messages.append(ChatMessage(role="user", content=current_content))
    return messages
