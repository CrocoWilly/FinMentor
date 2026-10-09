# Epic 4 設計文件 — 接上真實 LLM(本機 Ollama,三階段路徑)

日期：2026-08-18
狀態：已核可
前置文件：`docs/superpowers/specs/2026-07-22-finmentor-mvp-design.md`(MVP 總設計,優先)、
`docs/adr/0005-inference-path.md`、`docs/adr/0008-traditional-chinese-opencc.md`、
`API_SPEC.md` §3/§7、`FINMENTOR_PRD.md` §3(非目標)

本文件記錄 Epic 4 的設計收斂。凡與基線規格衝突,以 MVP 總設計與本文件為準。

---

## 1. 這個 epic 解決什麼

到 Epic 3 為止,聊天跑的是 `MockProvider`(固定回一段繁中 ETF 說明)。Epic 4 把它換成
**真實的、會思考的開放權重 LLM**,而且——因為 Epic 1 的 provider 抽象早已鋪好路,**業務
程式碼(`stream_turn`、持久化)幾乎不動**。

Epic 4 的完整目標是讓真模型**端到端產出「好、安全、繁體」的答案**,包含三塊緊密耦合的東西:
provider 串流管線、系統提示詞與安全護欄、OpenCC 繁體保證。用**本機 Ollama(小顆 Qwen)**
驗證;租用 GPU(階段 2)與美國託管(階段 3)因為是同一個 provider,靠設定切換即可,實際
接上留給之後的 ops。

---

## 2. 範圍

**IN(Epic 4 做)：**

- `OpenAICompatibleProvider`：httpx 串流打 `/v1/chat/completions`,滿足既有 `LLMProvider`
  介面;改 `providers/factory.py` 建構它;新增 LLM 環境變數。
- **系統提示詞 + 安全護欄**：導師人設、拒答個股買賣/時機並導回概念(設計 §10)、UI 免責聲明。
- **個人化**:把使用者 learning profile 塞進系統提示詞。
- **多輪對話**:把最近約 6 則訊息帶入 prompt(設計 D10 的訊息歷史部分)。
- **OpenCC 繁體後處理**(ADR-0008):逐段轉 `s2twp`,住在 provider 裡。
- **錯誤/逾時**:provider 拋分類錯誤 → `stream_turn` 送 `LLM_UNAVAILABLE`/`LLM_TIMEOUT`;
  `health_check` ping 端點使 `/ready` 反映模型狀態。
- 用**本機 Ollama(小顆 Qwen,約 3–4B)**驗證端到端。

**LATER(不在 Epic 4)：**

- 評估集 + 模型 bake-off(Qwen3-8B vs Llama-3-Taiwan-8B)—— 獨立一份 spec。
- 量化效能報告、負載測試實驗 B(設計 §11.5 週 4)。
- 併發佇列 + 超載 503 拒絕策略(設計 §11.1;需真實負載)。
- RAG 檢索 / embedding 與 prompt 的 3 個 RAG chunk(Epic 5)。
- 實際租 GPU(階段 2)、接美國託管(階段 3)—— 屬 ops,程式碼本 epic 已支援。

---

## 3. 架構與環境

延續四層,新增一個外部角色:**LLM 推論服務**。

```
你的 Mac (host)
├── 後端 Python (uv, :8000)   provider.stream_chat() 不變
│        │ HTTP
│        ▼
├── Ollama (獨立 macOS app, :11434)   ← 新角色,服務小顆 Qwen(OpenAI 相容端點)
├── 前端 Next.js (pnpm, :3000)         不變
└── Docker: Postgres (:5432)           不變
```

程式面改動很少:
1. 新增 `app/providers/openai_compatible.py`。
2. `app/providers/factory.py`:把 `raise NotImplementedError(...Epic 4)` 換成真的建構。
3. 新增環境變數:
   ```
   LLM_PROVIDER=openai_compatible
   LLM_BASE_URL=http://localhost:11434/v1     # 階段1 Ollama;階段2/3 換 GPU/託管網址
   LLM_MODEL=<小顆 Qwen tag>
   LLM_API_KEY=                                # Ollama 不需要;託管才要
   LLM_TIMEOUT_S=<寬鬆值>
   ```
   開發要快速迭代:`LLM_PROVIDER=mock` 一鍵切回。

**三階段靠同一個 provider(ADR-0005)**:Ollama / vLLM / 託管都是 OpenAI 相容端點,切換只改
`LLM_BASE_URL`,程式碼不動。所以 Epic 4 的程式一次涵蓋三階段,現在只用 Ollama 驗證。

**環境準備(帶開發者做)**:裝 Ollama → `ollama pull <小顆 Qwen>` → 設 `.env` → 重啟後端 →
前端問一句看串流。16GB 吃緊,故平常開發用 Mock、驗真模型才開 Ollama(設計 §4.4)。

---

## 4. `OpenAICompatibleProvider`

滿足既有介面 `stream_chat(messages, *, model) -> AsyncIterator[str]`(與 MockProvider 相同
契約,故上層不變)。內部:

```python
payload = {"model": ..., "messages": [{"role": m.role, "content": m.content} ...], "stream": True}
async with client.stream("POST", "/chat/completions", json=payload) as resp:
    async for line in resp.aiter_lines():
        if not line.startswith("data: "): continue
        data = line.removeprefix("data: ")
        if data == "[DONE]": break
        delta = json.loads(data)["choices"][0]["delta"].get("content")
        if delta:
            yield self._to_traditional(delta)     # OpenCC 逐段轉(§6)
```

- `client` 是 httpx async client,base_url = `LLM_BASE_URL`(三階段切換點)。
- `ChatMessage`(role/content)→ OpenAI messages 格式,幾乎一對一。
- 建構參數:`base_url` / `model` / `api_key`(託管才需)/ `timeout`。
- 一個 provider 打三種端點,因為協議相同,差異只在設定(ADR-0005)。

---

## 5. 系統提示詞、個人化、多輪歷史

真模型是通用的,需要指令定義角色與界線。由 **`app/service/prompt.py`** 組裝訊息列表,
`stream_turn` 呼叫它,**provider 保持通用**(人設/政策屬領域邏輯,不放 provider)。

組出的訊息列表 = `[系統提示詞(含 profile)] + [最近 ~6 則歷史] + [當前問題]`。

### 系統提示詞(草稿,已核可)

```
你是 FinMentor,一位個人理財課程的 AI 財經學習導師。
【目標】用繁體中文、台灣用語,幫助學生「理解」理財與投資的概念。採問答引導式教學:
先解釋概念,再舉生活化的例子。
【範圍與界線】你教的是「概念」,不是投資建議。你不是理財顧問,不推薦個股、不預測漲跌、
不提供買賣或進出場時機。
【安全規則】(重要)當使用者問「我該不該買 X」「現在能不能進場」「X 會漲嗎」這類個別買賣或
時機問題:禮貌婉拒,說明你只能教觀念、不能給個人化投資建議,並把話題導回背後的相關概念
(例如風險分散、資產配置、複利)。
【風格】依學生的程度調整深淺;beginner 用更白話、少術語。
```

對應設計 §10 安全護欄(拒答個股買賣/時機、導回概念)。

### 個人化
把使用者 learning profile(experience_level / learning_goal / preferred_style)附加進系統
提示詞,例如:「這位學生:經驗=beginner、目標=investment_basics、偏好=生活化例子。請據此
調整深淺與舉例。」這是「個人化 AI 財經導師」的核心賣點,成本低(讀一次 profile 套模板)。

### 多輪歷史
`stream_turn` 目前只送當前訊息 → 模型無法處理追問(「它跟股票差在哪?」)。改為載入該對話
最近約 6 則訊息一併送入。LLM 無記憶(每次請求需重送系統提示詞 + 歷史 + 當前問題),多輪與
個人化皆靠每次重新組裝並附上,而非模型記得。

### UI 免責聲明(§10 第 3 項)
聊天畫面加一行小字:「FinMentor 提供的是理財觀念教學,非投資建議。」(小前端加項)。

---

## 6. OpenCC 繁體保證(ADR-0008)

真 Qwen 會斷續漂簡體,系統提示詞壓不住。用 OpenCC `s2twp`(簡→繁 + 台灣用語)把模型每段
輸出**逐段轉繁體再 yield**,住在 `OpenAICompatibleProvider` 裡(`_to_traditional`)。

- **逐段轉(per-flush)**,不在最後才轉,不破壞串流即時性(ADR-0008)。
- 串流片段是完整文字字元(非切半位元組),逐段轉不會切壞字。
- 對已是繁體的文字轉換無損,無條件套用正確;轉換為查表、幾乎不增延遲。
- MockProvider 不套(本來就繁體)。
- 因 provider yield 的已是繁體,`stream_turn` 累加的 `partial` 也是繁體 → **串流與持久化
  一次都對**(滿足 ADR-0008「送使用者前或持久化前都要轉」)。
- 取捨:少數台灣詞組若被切在兩片段間,可能只轉到字級;不影響「是繁體」,必要時再升級為
  「累積到標點再轉」。MVP 逐段轉夠用。
- 相依:`uv add` OpenCC 套件,初始化 `s2twp` 轉換器重複使用。

---

## 7. 錯誤與逾時處理

沿用 Epic 3 已建的失敗路徑(`stream_turn` 的 try/except:標 `failed`、保留部分文字、使用者
訊息完好、送 error 事件、前端已會顯示)。Epic 4 只補「分類」。

| 情況 | 觸發 | 錯誤碼 |
|---|---|---|
| 端點連不上 | Ollama 沒開 / 網址錯(`httpx.ConnectError`) | `LLM_UNAVAILABLE` |
| 逾時 | 模型卡住 / 太慢(`httpx.TimeoutException`) | `LLM_TIMEOUT` |
| 其他未預期 | 回傳格式壞等 | `INTERNAL_ERROR` |

- provider 在對應 httpx 例外時拋 `LLMUnavailableError` / `LLMTimeoutError`(領域錯誤)。
- `stream_turn` 的 except 依錯誤型別送對應碼(其餘行為不變)。
- **逾時設寬**以配合 M4 慢首字(`LLM_TIMEOUT_S`);首字逾時寬、字間逾時可短。
- `health_check` ping 端點(如 `/v1/models`)→ Ollama 沒開時 `/ready` 回 503。
- 併發佇列(設計 §11.1)屬 LATER,不做。

---

## 8. 測試策略

真模型不確定、需 Ollama/網路 → **絕不進自動化測試**。

**關鍵技巧**:用 httpx MockTransport 攔截請求、回傳**預寫的假 SSE**,測 provider 的解析與
OpenCC(如餵含簡體的 delta → 斷言 yield 出繁體)。

**先寫測試(紅→綠)**:

- provider 解析 OpenAI SSE(yield 正確文字、遇 `[DONE]` 停)
- OpenCC 轉繁體(簡體片段 → 繁體)
- 錯誤分類(假端點拋 ConnectError/TimeoutException → provider 拋 `LLMUnavailableError`/
  `LLMTimeoutError`)
- 提示詞組裝(`service/prompt.py`:給 profile + 歷史 → 斷言訊息列表為 `[系統(含 profile)] +
  [最近6則] + [當前問題]`)
- 錯誤碼對應(`stream_turn`:會拋 `LLMTimeoutError` 的假 provider → error 事件碼 `LLM_TIMEOUT`、
  標 failed、部分文字保留)
- 工廠(`openai_compatible` → 建出 provider;缺 base_url/model 報錯)

**不先寫測試**:模型答得好不好(屬評估集,LATER)、Ollama 安裝、UI 免責聲明樣式。

**手動端到端(接真 Ollama,人驗一次)**:問「什麼是 ETF?」看真模型繁體串流;問「我該買
0050 嗎?」驗拒答並導回概念;追問「那它跟股票差在哪?」驗歷史注入;不同 profile 同一題驗
個人化;觀察慢/逾時行為。

**基礎設施**:沿用 Epic 2/3(Docker 測試庫、FakeVerifier、httpx ASGITransport)。

---

## 9. 完成定義

- 上述關鍵測試全綠,pytest 輸出附於 transcript;Epic 1/2/3 既有測試無回歸。
- `ruff check` 乾淨;前端 `pnpm build` 成功、`pnpm lint` 乾淨。
- 手動端到端(真 Ollama):真模型繁體串流可用、拒答個股買賣、多輪追問正確、不同 profile
  輸出有別、慢/逾時有合理錯誤。
- `LLM_PROVIDER` 可在 `mock` / `openai_compatible` 間切換,業務程式碼不變。
