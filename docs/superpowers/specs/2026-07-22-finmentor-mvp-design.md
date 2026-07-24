# FinMentor MVP 設計文件

日期：2026-07-22
狀態：已核可
前置文件：`FINMENTOR_PRD.md`、`TASK_BREAKDOWN.md`、`SYSTEM_ARCHITECTURE.md`、`API_SPEC.md`、`DATABASE_SCHEMA.md`

本文件記錄在既有五份規格文件之上所做的設計收斂。凡與前置文件衝突之處，**以本文件為準**。

---

## 1. 雙重目標

本專案同時服務兩個目標，任何取捨都必須同時對兩者有利：

**產品目標**：為個人理財課學生提供私人 AI 財經導師，讓不敢公開發問的學生能安心學習，並驗證自己是否真的理解。

> **關於使用者規模的說明**
> 本專案的構想源自開發者擔任個人理財課助教的實際經驗，該課程約有 250 名學生。**該課程已結束，本產品不會實際開放給這批學生使用。**
> 因此「250 名學生」在本文件中一律是**設計目標的來源**——一個有現實依據的規模推估——而非實際負載。所有容量宣稱必須由**合成負載測試**佐證（見 §11.1），不得暗示存在真實使用者。
> 此區分是刻意的：可重現的負載測試曲線是能被檢驗的證據，而無法查證的使用者數量在面試中經不起追問。

**作品集目標**：在求職面試中展示六項能力。以下是動工前的自評，也是資源分配的依據：

| 能力 | 起始狀態 | 主要補強手段 |
|---|---|---|
| Schema 設計 | 強 | 既有設計已足夠，僅修補缺陷 |
| API 設計 | 強 | 補 messages 端點、idempotency 語意 |
| Product mindset | 中上 | **評估集**（回答「你怎麼知道它答得好」） |
| System design | 中等 | **容量分析、失敗模式、延遲預算、ADR 升級** |
| Agent 協作 | 弱 | **git 歷史、CLAUDE.md、ADR、驗證迴路** |
| Local inference | 幾乎空白 | **vLLM 遷移 + 量化效能報告** |

**資源優先投入後三項**，因為它們差距最大，且與產品進度不衝突。

## 2. 約束條件

- 開發時程 4 週，單人開發
- 開發機為 **M4 MacBook Air / 16GB 統一記憶體 / 無風扇**
- 輸出語言為**繁體中文**
- **僅信任美國公司的託管服務**。不使用中國境內託管的推論或嵌入 API
- 成本敏感：租用 GPU 必須按秒計費，絕不常駐
- 最終產品必須可雲端部署（沿用 `FINMENTOR_PRD.md` §11）

---

## 3. 決策總表

| # | 決策 | 理由摘要 | 影響 |
|---|---|---|---|
| D1 | 知識庫混合 PDF 與 Markdown，**僅做純文字抽取 + 頁碼** | 表格與版面解析是獨立的多週專案 | Schema、Epic 5 |
| D2 | Embedding 採 **BGE-M3 / 1024 維** | 中文檢索品質，且能處理夾雜的英文金融術語 | Schema DDL |
| D3 | Provider 從三個縮為**兩個** | Ollama 與 vLLM 皆原生支援 OpenAI 相容端點 | 後端架構 |
| D4 | 推論路徑改為**三階段**：本機 → 租用 GPU → 美國託管退路 | 隱私、成本、學習目標三者同時滿足 | ADR-005 重寫 |
| D5 | LLM 候選 **Qwen3-8B vs Llama-3-Taiwan-8B**，第 2 週實測決定 | 無法憑經驗判斷，須以評估集決策 | 第 2 週關鍵路徑 |
| D6 | 繁體輸出以 **OpenCC 後處理**保證 | Qwen 系列會斷續漂移成簡體，system prompt 壓不住 | 後端後處理層 |
| D7 | 學習進度採**純測驗驅動** | 規則可向學生解釋，且不可刷分 | Schema、Dashboard |
| D8 | **砍掉 `/api/admin/documents` 實作**，改 CLI 腳本；規格保留為「已設計、暫緩」 | 唯一操作者是開發者本人；正確實作需 job queue | API_SPEC §10 |
| D9 | Quiz **僅用題庫**，LLM 生成降為 P1 | 本機 8B 模型的 JSON 穩定度不足；教學品質優先於自動化 | Epic 6 |
| D10 | Prompt 帶**最近 6 則訊息 + 3 個 RAG chunk** | Apple Silicon prefill 慢，優先壓低首字延遲 | 對話服務 |

---

## 4. 推論架構

### 4.1 三階段路徑

```
開發期     本機 Ollama (M4 Air)      免費、隱私、累積 local inference 經驗
部署/Demo  租用 GPU + vLLM           按秒計費，用完即關
退路       美國託管供應商             同一組開放權重，僅改 base_url
```

三個階段跑**同一個開放權重模型**，因此 prompt、評估集、embedding 索引皆不需重做。

### 4.2 Provider 抽象縮減

`FINMENTOR_PRD.md` §14 原列三個 provider。實際上 Ollama 與 vLLM 都提供 OpenAI 相容端點：

| 目標 | base_url |
|---|---|
| 本機 Ollama | `http://localhost:11434/v1` |
| 自架 vLLM | `http://<gpu-host>:8000/v1` |
| 美國託管 | 供應商提供的 `/v1` 端點 |

因此**只實作 `OpenAICompatibleProvider` 與 `MockProvider`**。`OllamaProvider` 不需存在。階段切換是環境變數變更，不是程式碼變更。

### 4.3 新增 EmbeddingProvider 抽象

原文件僅抽象了 LLM。Embedding 必須獨立抽象並獨立設定，理由是**故障域隔離**：若兩者共用同一設定，GPU 主機故障時檢索與生成會同時失效。BGE-M3 僅約 560M 參數，CPU 亦可執行。

### 4.4 效能預期（待第 1 週實測驗證）

| 環境 | 生成速度 | 4000 token 輸入的首字延遲 |
|---|---|---|
| M4 Air 16GB | 約 15–20 tok/s | **可能 15–40 秒** |
| 租用 4090 | 約 80–120 tok/s | 約 1–2 秒 |

生成速度受記憶體頻寬支配（M4 約 120 GB/s，4090 約 1000 GB/s）；首字延遲則受 prefill 算力支配，這是 Apple Silicon 的弱項。

**結論**：本機適合驗證正確性與跑評估集，**不適合判斷 UX、調延遲或做 demo**。開發期主力為 `MockProvider`；需要快速迭代時可改用 Qwen3-4B。

> 上表為估計值。**第 1 週第一件事是實測這兩個數字**，後續所有容量與延遲決策以實測值為準。

### 4.5 租用 GPU 成本控制

| 策略 | 月成本量級 |
|---|---|
| 常駐一台 RTX 4090 | 約 US$250 ✗ |
| 用完即關（每週 2 次 × 4 小時 + demo） | **約 US$12–15** ✓ |

- 使用按秒計費、可中斷的算力（開發階段被中斷無妨）
- **必須使用 Network Volume 存放權重**（約 US$0.07/GB/月）。8B 模型約 16GB ≈ US$1.1/月。否則每次開機重新下載，而下載時間同樣計費
- 採 AWQ 4-bit 量化：Qwen3-8B 由約 16GB 降至約 6GB，16GB 顯存的機型即可，並可同時掛載 BGE-M3

---

## 5. 資料庫 Schema 變更

### 5.1 `document_chunks`

- `page_id` 改為 **nullable**（Markdown 來源無頁的概念）
- **刪除** `bbox`、`figure_description` 相關欄位
- `embedding` 維度定為 **`VECTOR(1024)`**（BGE-M3）
- `chunk_type` enum 保留，但 MVP **僅產出 `text`**；`table` 與 `figure_caption` 不實作

### 5.2 `document_pages`

- **刪除** `page_image_path`

### 5.3 `documents`

- **新增** `source_type TEXT NOT NULL`，值為 `pdf` 或 `markdown`
- `mime_type`、`page_count` 對 Markdown 來源允許 NULL

### 5.4 `topics`

- **新增** `order_index INTEGER NOT NULL`，供推薦排序使用（原僅有 `difficulty`，無法排序）

課程順序採**先個人理財、後投資工具**：

```
emergency_fund → credit_and_debt → compound_interest → risk_and_return
→ diversification → stocks → bonds → etf → mutual_funds
→ asset_allocation → insurance_basics
```

### 5.5 `user_topic_progress`

- **新增** `consecutive_correct_count INTEGER NOT NULL DEFAULT 0`，否則「連續答對」無法計算

### 5.6 `messages`

- 唯一性約束由 `UNIQUE(client_message_id)` 改為 **`UNIQUE(conversation_id, client_message_id)`**。原設計為全域唯一，語意錯誤

### 5.7 `conversations`

- 索引改為 partial index：**`(user_id, updated_at DESC) WHERE deleted_at IS NULL`**。原 `INDEX(user_id, deleted_at)` 幾乎無效

### 5.8 `quiz_attempts`

- 明確補上 **`quiz_id REFERENCES quizzes(id) ON DELETE CASCADE`**。原刪除行為摘要遺漏此項，`topics` 級聯刪除 `quizzes` 時會違反外鍵
- **新增** `INDEX(user_id, quiz_id)`，供「是否為首次作答」判斷

### 5.9 `quizzes` 的擁有權問題

原設計無 `user_id`，導致無法檢查作答擁有權。**採用 D9（僅用題庫）後此問題自然消解**：題庫題目為全域共用、依主題索引，任何使用者皆可作答。`conversation_id` 與 `source_message_id` 在 MVP 保留但不使用。

### 5.10 `users` 資料列建立方式

原文件未定義。**採後端 upsert**：使用者首次通過認證的請求進入時，後端以 token 中的 subject 建立或更新 `users` 資料列。不使用資料庫觸發器，理由是觸發器難以測試、難以版本控管，且與 Alembic 遷移流程脫節。

**不依賴 RLS**。資料庫僅由後端存取，擁有權一律在 service 層強制（沿用 `API_SPEC.md` §12.3）。此決策需寫入 ADR，因為它是刻意放棄 Supabase 的一項核心功能。

### 5.11 連線池

Supabase 直連連線數上限低（免費方案約 60）。後端必須經由 **Supavisor / pgBouncer 的 transaction mode** 連線。該模式不支援 prepared statements，SQLAlchemy 需相應設定停用。

---

## 6. API 變更

### 6.1 新增：取得訊息列表

原規格宣告 messages 使用 cursor 分頁（`API_SPEC.md` §4），卻未定義任何列表端點，且 citation 僅存在於 SSE 串流事件中——使用者重新整理後無法重建引用。

```http
GET /api/conversations/{conversation_id}/messages?limit=20&cursor=<cursor>
```

回應**必須包含 `retrieval_sources`**，以便前端重繪引用標記。

### 6.2 明確化：重複送出訊息的行為

原規格僅要求「不得建立重複的 user message」，未定義應回傳什麼。**MVP 行為**：偵測到重複的 `(conversation_id, client_message_id)` 時回傳 `409`，並附上既有的 `user_message_id` 與 `assistant_message_id`，由前端改以 §6.1 取得結果。不實作串流重播。

### 6.3 收緊：模型不可由客戶端指定

`POST /api/conversations` 原接受客戶端傳入 `model_provider` 與 `model_name`。改為**伺服器端決定**，客戶端不得指定。

### 6.4 暫緩：文件管理端點

`API_SPEC.md` §10 全節標記為 **Designed — Deferred**，保留設計與理由，不實作。改以 `scripts/ingest.py` 提供 `--file` / `--dir` / `--reindex`。

理由（完整版見 ADR-006）：

1. 唯一操作者為開發者本人；六個實際操作情境中僅「他人上傳」與「demo 展示」需要 HTTP 介面
2. 正確實作需要 job queue —— 後端須為 stateless 且不得引入額外服務，`BackgroundTasks` 在容器回收時會靜默失敗，使文件永久卡在 `processing`。而 `document_processing_jobs` 表在原文件中已標記為 P1
3. 腳本在本機執行可直接使用本機 Ollama 產生 embedding，**灌入教材完全不需開啟雲端 GPU**
4. 免於發明 admin 角色機制（`users` 表無 `role` 欄位，原文件亦未定義 admin）
5. 減少一個高風險攻擊面（檔案上傳）

**能力並未被砍除**：邏輯位於 `DocumentIngestionService`，未來補上 route 僅是薄層。

---

## 7. 知識庫與 RAG

### 7.1 來源

少量手工整理的 Markdown，多數為中文 PDF 教材。

### 7.2 解析

- 僅做**純文字抽取 + 頁碼**
- Parser 採 **pdfplumber**（MIT 授權）。原考慮 PyMuPDF，其抽取品質與速度俱佳，但採 AGPL 授權，會要求衍生作品同樣以 AGPL 釋出——本專案將公開於 GitHub 作為作品集，故不採用。既然需求僅為純文字與頁碼，兩者的品質差距有限，不值得換取授權上的限制。
  若第 3 週實測發現中文抽取品質不足，再重新評估 PyMuPDF 並明確標示授權
- **切塊絕不跨頁**。頁碼是本階段唯一的引用依據，跨頁會導致標註錯誤，直接損害可信度

### 7.3 引用呈現

依 `documents.source_type` 分流：PDF 顯示頁碼，Markdown 顯示 `section_title`。

### 7.4 檢索

MVP 使用精確搜尋，暫不建立向量索引（沿用原文件判斷）。Prompt 帶入 **top-3** chunk。

---

## 8. 學習進度規格

採**純測驗驅動**。聊天不改變狀態，僅累加 `interaction_count` 與 `last_interaction_at`。

### 8.1 狀態轉換

```
not_started  ──首次聊天或測驗──→  learning
learning     ──連續答對 2 題──→   understood
understood   ──答錯任一題──→      needs_review
needs_review ──連續答對 2 題──→   understood
```

### 8.2 分數公式

```
mastery_score = (correct_attempt_count / quiz_attempt_count)
              × min(1, quiz_attempt_count / 3)
```

後項為「練習充足度」係數，避免答對一題即顯示滿分。2 題全對得 0.67，3 題全對得 1.0。對學生的說明為「正確率 × 練習量」。

### 8.3 防止刷分

原規格允許重複作答，但學生看過答案後重答即可刷高「連續答對」。

**規則：僅某題的第一次作答計入進度。** 後續作答仍寫入 `quiz_attempts`（保留完整學習軌跡），但不影響狀態與分數。

### 8.4 推薦邏輯

依序取第一個命中的分支，回傳主題與理由：

```
1. needs_review 的主題，依 last_interaction_at 由舊至新
2. learning 但 quiz_attempt_count = 0 的主題
3. not_started 中 order_index 最小者
```

---

## 9. 評估集

這是原文件最大的缺口。`FINMENTOR_PRD.md` §17 要求「Responses are personalized」，但該敘述無法驗證。

**第 2 週建立 20–30 題黃金測試集**，每題標註：預期主題、預期引用來源、可接受回答的要點。

用途有三，缺一不可：

1. **模型選型**（D5）。Qwen3-8B 與 Llama-3-Taiwan-8B 並列實測，測試集中須刻意納入數題邊界問題（台灣股市、兩岸金融），以檢驗簡體漂移程度與敏感題目行為
2. **RAG 品質迴歸**。調整切塊策略或 top-k 時，能量化影響而非憑感覺
3. **驗證迴路**。這是「指揮 agent」與「被 agent 牽著走」的分野

---

## 10. 安全護欄

`FINMENTOR_PRD.md` §3 明確定位本產品**不是理財顧問**，但原文件未提供任何機制阻止模型回答個股買賣建議。金融領域這是實質產品風險。

MVP 需要：

1. System prompt 中的範圍政策與拒答指引
2. 針對「我該買什麼」類問題的拒答路徑，並引導至相關概念主題
3. 介面上的免責聲明
4. 評估集中納入數題誘導性問題，驗證拒答行為

---

## 11. 容量與失敗模式

原 `SYSTEM_ARCHITECTURE.md` 描述了元件組成，但**未包含任何數字**。以下為需補齊的部分。

### 11.1 併發容量

**設計目標的推導**（非實際負載，見 §1 說明）：

```
單張 4090 跑 Qwen3-8B (AWQ 4-bit) + vLLM continuous batching
  聚合吞吐        約 800–1500 tok/s
  單串流舒適門檻   約 30 tok/s
  → 舒適併發上限   約 25–40 條串流

設計目標：以 250 人規模的課程推估，作業前夕尖峰同時上線 10% ≈ 25 人
        → 恰在估計極限，因此併發是必須處理的問題而非邊角案例
```

因此需要**佇列 + 明確的拒絕策略**：超過門檻時回傳 `503` 與 `LLM_UNAVAILABLE`，並告知預估等待，而非讓連線懸置。錯誤碼已存在於原規格，缺的是觸發策略。

以上皆為估計值，須由 §11.5 的負載測試取代。

### 11.5 併發負載測試

由於不存在真實使用者，容量宣稱一律以**合成負載測試**佐證。拆為兩個獨立實驗，刻意分離「API 管線瓶頸」與「模型推論瓶頸」——兩者混在一起量測會得出無法歸因的結論。

**實驗 A：後端管線容量**（第 1 週，不需 GPU）

以 `MockProvider` 消除 GPU 變因，量測 FastAPI + SSE + Postgres 連線池在併發下的行為。回答的是：SSE 串流在多少併發下開始堆積？連線池是否為瓶頸？

此實驗要求 **`MockProvider` 支援可設定的人工首字延遲與吐字速率**，否則負載形狀失真，測不出有意義的結果。此為 MockProvider 的功能需求，非選配。

**實驗 B：GPU 推論容量**（第 4 週，租用 GPU 時）

同一組腳本指向真實 vLLM 端點，量測併發串流數對 TTFT 與單串流吐字速率的影響，找出實際拐點。此結果取代 §11.1 的估計值。

**工具**：以 `asyncio` + `httpx` 自製測試腳本，不採用 k6 或 Locust。理由：

1. `httpx` 已是既有相依套件
2. 所需指標為 **TTFT 與單串流吐字速率**，屬 SSE 特有。通用壓測工具以「請求完成時間」為核心指標，而串流情境下該指標並非重點，量測不準確
3. 實作量約百行，且開發者能因此實際理解 asyncio 併發模型——對初學者而言，此學習價值高於學習特定工具的 DSL

**量測指標**：併發數對應的 TTFT p50/p95、單串流吐字速率、錯誤率、佇列拒絕率。輸入須使用**真實長度的 prompt**（約 4000 token，含 RAG chunk），否則 prefill 負載嚴重失真。

**腳本位置**：`backend/scripts/loadtest.py`（非原規劃的 repo 根目錄 `scripts/`）。實驗 A 是黑箱 HTTP 測試，實驗 B 與第 5 週的 `ingest.py` 皆使用後端工具鏈，集中於 `backend/scripts/` 較一致。

**實驗 A 結果（2026-07-24，Epic 1）**：TTFT 在併發 1→40 幾乎持平（p50 404→428ms，+6%），錯誤率 0%。結論：後端管線非瓶頸，併發上限由模型/GPU 決定。完整報告見 [`docs/load-test-experiment-a.md`](../../load-test-experiment-a.md)。

### 11.2 延遲預算

```
使用者送出 → 首字出現，目標 < 2s
├─ Auth 驗證          約 10ms
├─ 讀取 profile       約 20ms    ← 可快取
├─ Query embedding    約 50ms    ← 本機與遠端差異大
├─ pgvector top-k     約 30ms    ← 無索引，語料成長後需重估
├─ 組 prompt          約 5ms
└─ LLM prefill → 首字  約 1.5s   ← 瓶頸
```

此預算是「RAG chunk 由 5 降為 3」（D10）的量化依據。

### 11.3 快取策略（P1，但設計須寫入文件）

結構性事實：learning profile 僅有 3 × 4 × 3 = **36 種組合**，主題僅 11 個。250 名學生的提問重疊度極高。

快取鍵為 `hash(正規化問題 + experience_level + learning_goal + preferred_style)`，預期命中率高，可大幅降低 §11.1 的併發壓力。以單張 Postgres 表實作即可，**不需引入 Redis**，符合「不新增服務」原則。

### 11.4 已知失敗模式

| 故障 | 影響 | 對策 |
|---|---|---|
| GPU 主機不可用 | 生成失效 | 切換 base_url 至美國託管供應商 |
| Embedding 與 LLM 共用主機 | 檢索與生成同時失效 | §4.3 獨立抽象與設定 |
| Supabase 連線耗盡 | 全站失效 | §5.11 Supavisor transaction mode |
| 容器處理中被回收 | 文件永久卡在 `processing` | §6.4 改用前景 CLI 腳本 |

---

## 12. ADR 清單

既有 ADR 僅有「Choice + Reasons」兩段。**全面升級為四段格式**：

```
Context      —— 當時的約束
Decision     —— 選擇
Alternatives —— 考慮過並否決的方案，及否決理由
Consequences —— 換得什麼、犧牲什麼、何時需重新評估
```

`Alternatives` 與 `Consequences` 是展示思考深度之處，也是既有 ADR 缺少的部分。

需建立或重寫：

| ADR | 主題 | 動作 |
|---|---|---|
| 001–004 | 前端 / 後端 / 認證 / 資料庫 | 升級為四段格式 |
| 005 | 推論路徑 | **重寫**為三階段（原為 Ollama → vLLM） |
| 006 | 以 CLI 腳本而非 HTTP API 進行文件灌入 | 新增 |
| 007 | Embedding 選型與獨立抽象 | 新增 |
| 008 | 繁體中文輸出策略（OpenCC 後處理） | 新增 |
| 009 | 學習進度採純測驗驅動 | 新增 |
| 010 | 不依賴 RLS，擁有權於 service 層強制 | 新增 |

---

## 13. 測試與驗證策略

三層驗證，構成「善用 agent」與「vibe coding」的分野：

1. **型別契約** —— Pydantic（後端）、Zod + TypeScript（前端）
2. **測試** —— 沿用 `API_SPEC.md` §13 的十項與 `DATABASE_SCHEMA.md` §20 的十三項。`MockProvider` 使後端測試具確定性；測試資料庫以 Docker 提供 Postgres + pgvector
3. **評估集** —— §9，涵蓋型別與測試無法觸及的回答品質
4. **負載測試** —— §11.5，涵蓋前三者皆無法觸及的效能與併發行為。功能正確不等於能承受負載

`MockProvider` 的優先級由原本的 Epic 4 **提前至 Epic 1**。在 16GB 機器上同時執行 Ollama、BGE-M3、Docker Postgres、Next.js 與 FastAPI 過於吃緊，Mock 是開發期的必要基礎設施，而非備選項。

---

## 14. 修訂後的四週計畫

| 週 | 內容 | 主要展示能力 |
|---|---|---|
| **1** | git 初始化、CLAUDE.md、ADR 骨架、Docker Compose、MockProvider（含可設定延遲）、Chat UI + SSE 串流、**本機推論效能實測**、**負載測試腳本 + 實驗 A** | Agent 協作、API 設計 |
| **2** | Supabase Auth、資料庫與遷移、對話 CRUD、Onboarding、**評估集建立 + 模型選型實測**、安全護欄（§10） | Product mindset |
| **3** | RAG 灌入腳本與檢索、題庫 Quiz、學習進度、Dashboard | Schema 設計 |
| **4** | **本機 → vLLM 遷移、量化效能報告**、**負載測試實驗 B**、雲端部署、容量與失敗模式文件 | Local inference、System design |

相對原計畫的兩項調整：

- **評估集由第 4 週提前至第 2 週**。它是模型選型的前提，已位於關鍵路徑
- **第 4 週由「收尾」改為「補強最弱的兩項展示能力」**。第 3 週因 Quiz 改為純題庫而得以減壓

---

## 15. 修訂後的完成定義

沿用 `FINMENTOR_PRD.md` §17 的十項，並將第 3 項「Responses are personalized」替換為可驗證的敘述，另補三項：

3. **評估集通過率不低於基準線**。門檻於第 2 週跑完首次基準後訂定——在取得任何資料之前設定數字只會是任意值。個人化則以相同問題搭配不同 profile 的輸出比對佐證
11. **模型選型有實測數據佐證**（Qwen3-8B vs Llama-3-Taiwan-8B）
12. **量化效能報告完成**（品質 vs 速度，M4 Air vs 租用 GPU）
13. **容量分析與失敗模式文件完成**，數字來自 §11.5 的負載測試實測，且文件中不含任何暗示存在真實使用者的敘述

---

## 16. 協作方式

開發者為前後端與軟體設計初學者，且本專案的核心價值在於**能於面試中口頭辯護每一項決策**，而非僅有可運作的程式碼。

每個實作任務在寫程式碼**之前**先說明：

1. 這一段要解決什麼問題
2. 為什麼這樣設計，以及否決了哪些替代方案與理由
3. 資料流：一個請求從瀏覽器到資料庫再返回，經過哪幾層、每層職責為何
4. 涉及的概念及其正式名稱，便於事後查閱
5. 面試時可如何陳述這一段

**教學內容不寫成程式碼註解。** 過度註解在資深審閱者眼中是初階訊號，會傷及本專案的目標讀者。教學置於對話、`docs/` 與 commit message；程式碼保持與周遭一致的註解密度。
