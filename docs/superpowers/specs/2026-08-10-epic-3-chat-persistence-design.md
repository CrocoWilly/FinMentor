# Epic 3 設計文件 — 聊天持久化與訊息生命週期

日期：2026-08-10
狀態：已核可
前置文件：`docs/superpowers/specs/2026-07-22-finmentor-mvp-design.md`(MVP 總設計,優先)、
`docs/superpowers/specs/2026-07-27-epic-2-auth-and-data-design.md`、`API_SPEC.md` §7、
`DATABASE_SCHEMA.md` §6(messages)、`docs/adr/0010-ownership-in-service-layer.md`

本文件記錄 Epic 3 的設計收斂。凡與基線規格衝突,以 MVP 總設計與本文件為準。

---

## 1. 這個 epic 解決什麼

Epic 1 交付了「會串流但無記憶」的聊天;Epic 2 交付了身分、擁有權、對話與訊息資料表。
Epic 3 把兩者**融合**:把匿名的 `POST /api/chat/stream` 升級成正式的、帶身分且持久化的
`POST /api/conversations/{id}/messages`,並補上訊息的完整生命週期(串流、取消、失敗、
冪等、歷史載入)。

**現實限制**:真 LLM 屬 Epic 4,RAG 檢索與 citation 屬 Epic 5。因此 Epic 3 的所有串流
**仍跑在 MockProvider 上**,建立的是「訊息持久化與生命週期」的骨架;Epic 4/5 只需把 Mock
換成真模型、把檢索事件填入,骨架不重寫。

---

## 2. 範圍

**IN(Epic 3 做):**

- `POST /api/conversations/{id}/messages`:驗擁有權 → 存使用者訊息 → 建助理占位 → 串流
  → 收尾定狀態。仍用 MockProvider。
- 訊息生命週期:completed / cancelled(保留部分文字)/ failed(保留使用者訊息)。
- 冪等:重複 `client_message_id` → 409 + 既有訊息 id(設計文件 §6.2),不重播串流。
- `GET /api/conversations/{id}/messages`:cursor 分頁載入歷史,含 `retrieval_sources` 欄位。
- 第一句自動命名對話(`title_source=generated`),不需 LLM。
- 前端:對話列表側欄(A)、明確新增對話(甲)、切換載入歷史、送訊息帶 token 與
  `client_message_id`、取消/失敗 UI。

**LATER(不在本 epic):**

- 真 LLM(Epic 4)、RAG 檢索與 citation 事件內容(Epic 5;欄位與管線本 epic 先接)。
- 主題分類(`topic_id`)、學習進度累加(相關表更後面才建)。
- `regenerate_from_message_id`(重新生成)。
- 併發佇列 + 超載 503 拒絕策略(設計文件 §11.1;需真負載,刻意延後,避免過度工程)。

---

## 3. 端點與訊息生命週期(核心)

### 3.1 新端點

```
POST /api/conversations/{conversation_id}/messages   → text/event-stream
```

### 3.2 一次成功問答的資料流

```
① 驗擁有權(service 層;非本人 → CONVERSATION_NOT_FOUND / 404)
② 存使用者訊息        role=user, status=completed（先存,失敗也不丟)
③ 建助理訊息占位      role=assistant, status=streaming, content=""
④ SSE: start {user_message_id, assistant_message_id}
⑤ 串流,每個 token:SSE token {content};同時累加於記憶體 partial
⑥ 串完:一次寫回助理訊息 content=partial, status=completed
   → SSE metadata {tok/s...} → done {assistant_message_id, status:"completed"}
```

### 3.3 兩個關鍵設計

- **使用者訊息先存、且 completed**:AI 成敗與否,「使用者問了什麼」都不丟(API_SPEC §7.1)。
- **助理訊息先建占位、收尾才寫完整內容**:占位讓它一出生就有 id(供 `start` 事件)並在 DB
  可見;串流時只累加於記憶體,**結束時一次寫回**,避免每 token 一次 DB 寫入。取消/失敗時
  改為把「目前 partial」寫回。**三種結局都只寫一次 DB。**

### 3.4 狀態機

```
assistant: streaming ──串完──→ completed
                     ├──取消──→ cancelled（保留部分文字)
                     └──失敗──→ failed（保留使用者訊息)
```

### 3.5 分層

- **route**:把 service 的領域事件翻成 SSE frame(沿用 Epic 1)。
- **service**(`message_service`):編排擁有權 / 存 / 串流 / 收尾定狀態 — 規則所在。
- **repository**(`message_repo`,Epic 2 預留):實際 SQL。
- **`service/chat.py`**(Epic 1 的 TTFT 量測)保留並被重用;message_service 在其外包持久化。

---

## 4. 冪等

- 前端為每次送出生成 `client_message_id`(UUID);**重試沿用同一個**。
- 後端用 **insert-and-catch**:直接插入使用者訊息,靠 `UNIQUE(conversation_id,
  client_message_id)`(設計文件 §5.6)偵測重複——插入成功=新訊息;撞唯一約束(IntegrityError)
  =重試 → 回 **409** + 既有 `user_message_id` / `assistant_message_id`,**不重播串流**。
- 原子偵測(同 users upsert 的競態防護),讓資料庫約束當唯一裁判,無「查完到插入」的空隙。

---

## 5. 取消與失敗

依 API_SPEC §7.3 / §7.4。三種結局匯流到同一個「把 partial 寫回 + 設狀態」收尾
(程式上為 try/except/finally):

| 結局 | 觸發 | content | status | 使用者訊息 |
|---|---|---|---|---|
| 完成 | 串流自然結束 | 全文 | completed | 不變 |
| 取消 | 偵測 `request.is_disconnected()` | 已累積 partial | cancelled | 不變 |
| 失敗 | provider 拋例外 | 已累積 partial | failed | 不變(早已 completed) |

- 取消:停止向 provider 取 token(真 GPU 時省成本);不影響進度(進度表尚未建,自然滿足)。
- 失敗:送 `error` 事件,只給安全訊息,不洩漏內部細節(Epic 2 錯誤紀律)。
- 斷線後仍可寫 DB:斷的是回傳連線,後端串流程序仍在;收尾寫入須用後端自己的 session。

---

## 6. 歷史載入

```
GET /api/conversations/{conversation_id}/messages?limit=20&cursor=...
```

- 先驗對話擁有權(非本人 → 404),再 cursor 分頁撈其下訊息。結構同 Epic 2 對話列表。
- 回應含 **`retrieval_sources`**:引用在串流當下透過 SSE 即時送,重整後即失;必須存入訊息並
  於歷史載入回傳(設計文件 §6.1),否則重整後引用消失。**值到 Epic 5 才有內容,本 epic 先接
  欄位與管線。**
- 顯示為舊→新(對話由上往下);分頁從最新往回撈、顯示時順回來。不一次全撈。

---

## 7. 前端

- **側欄**(A):TanStack Query 打 `GET /api/conversations` 列出;「+ 新對話」打
  `POST /api/conversations`(甲,明確新增)後切換;可刪除。
- **切換對話**:用 §6 的 `GET .../messages` 載入歷史;重整不消失(訊息來自 DB)。
- **送訊息**:改打 `POST /api/conversations/{id}/messages`,帶 Supabase token 與
  `client_message_id`(重試沿用)。串流核心沿用 Epic 1 的 fetch+ReadableStream(當初不選
  EventSource 正是為了能 POST + 帶 header,此時回報);收 `start` 事件對應真實訊息 id。
- **自動標題**:送出第一句後 invalidate 對話列表,側欄標題由「新對話」變為該句。
- **取消/失敗 UI**:沿用 Epic 1 的停止鈕與錯誤顯示,對應後端 cancelled / failed。

---

## 8. 測試策略

**先寫測試(紅→綠→重構)** 的關鍵邏輯:

- 使用者訊息先存:AI 失敗後仍完好
- 正常完成:助理訊息=全文、completed
- 取消保留部分文字:中斷後=部分、cancelled(CLAUDE.md 點名)
- 失敗保留部分文字:拋錯後=部分、failed;使用者訊息不動(CLAUDE.md 點名)
- 冪等:重複 client_message_id → 不建第二筆、409 + 既有 id(CLAUDE.md 點名)
- 擁有權:對別人的對話送訊息 / 載歷史 → 404
- 歷史載入:存入的訊息 GET 撈得回、含 retrieval_sources 欄位
- 自動標題:第一句 → 標題=該句、title_source=generated

**不先寫測試**:側欄樣式、切換接線、輸入框等 UI。

**串流測試技巧**:用 MockProvider 的確定性與可設定延遲——吐幾字後暫停以測「取消」;用故意
拋例外的假 provider(Epic 1 `FailingProvider` 先例)測「失敗」。基礎設施沿用 Epic 2
(Docker `finmentor_test`、Alembic 建 schema、每測試後清、FakeVerifier、httpx
ASGITransport)。

---

## 9. 完成定義

- 上述關鍵測試全綠,pytest 輸出附於 transcript;Epic 1/2 既有測試無回歸。
- 手動端到端:登入 → 新對話 → 送訊息(串流)→ 重整後歷史仍在 → 取消一次(cancelled、
  部分文字保留)→ 重複送出(409)→ 別人的對話 404。
- `ruff check` 乾淨;前端 `pnpm build` 成功、`pnpm lint` 乾淨。
