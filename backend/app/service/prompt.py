"""Builds the message list sent to the model: system prompt (persona + safety guardrails,
design §10) + the student's profile (personalization) + retrieved course material (RAG,
Epic 5) + recent history (multi-turn) + the current question. Pure — the DB loading and the
retrieval live in prepare_turn. The model is stateless, so this whole list is re-sent every
turn."""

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

REFERENCE_HEADER = "【參考教材】"
PASSAGE_SEPARATOR = "\n---\n"


def build_messages(profile, history, current_content: str, chunks=None) -> list[ChatMessage]:
    system = SYSTEM_PROMPT
    if profile is not None:
        system += (
            f"\n【這位學生】經驗={profile.experience_level}、"
            f"目標={profile.learning_goal}、偏好={profile.preferred_style}。"
            "請據此調整深淺與舉例。"
        )
    if chunks:
        # Appended to the system prompt rather than the user's message: the model should
        # treat this as background, and the question should stay the last message. History
        # is loaded from the DB as clean `content`, so this block never pollutes later turns.
        passages = PASSAGE_SEPARATOR.join(c.content for c in chunks)
        system += (
            f"\n{REFERENCE_HEADER}以下段落取自課程教材（段落之間以 --- 分隔），"
            "回答時優先依據它們；若教材內容不足以回答，依你的通識回答即可，"
            "不要編造教材內容。不要在回答中自行標註或描述來源"
            "（編號、頁碼、教材名稱、章節名稱都不要寫），來源會另外顯示給學生。舉例時若要用到具體數字，請取自上面的教材段落；"
            "教材沒有提供數字時，用文字說明比例或方向關係即可，"
            "不要自己編造金額或百分比。\n"
            f"{passages}"
        )
    messages = [ChatMessage(role="system", content=system)]
    for m in history:
        if m.role in ("user", "assistant") and m.content:
            messages.append(ChatMessage(role=m.role, content=m.content))
    messages.append(ChatMessage(role="user", content=current_content))
    return messages
