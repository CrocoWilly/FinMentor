# Epic 5 設計文件 — 知識庫灌入與 RAG 檢索

日期：2026-10-09（2026-10-10 依語料實測修訂 §2/§3/§4.3/§6/§14，含表格抽取驗證）
狀態：待核可
前置文件：`docs/superpowers/specs/2026-07-22-finmentor-mvp-design.md`（MVP 總設計，優先）、
`docs/adr/0006-ingestion-cli-not-api.md`、`docs/adr/0007-embedding-bge-m3.md`、
`docs/adr/0012-retrieval-dense-only.md`、`docs/adr/0013-chunking-merge-pages-extract-tables.md`、
`DATABASE_SCHEMA.md` §11–13、`API_SPEC.md` §7（citation 事件）

本文件記錄 Epic 5 的設計收斂。凡與基線規格衝突，以 MVP 總設計與本文件為準。

---

## 1. 這個 epic 解決什麼

到 Epic 4 為止，模型完全憑預訓練知識回答。它流暢、但**無法被查核**，而且會在台灣市場的事實上出錯
（實測：把 0050 說成「元大證券的股票」、把華為放進台灣科技指數）。這對一個教學產品是致命的——
學生沒有能力分辨哪一句是對的。

Epic 5 讓回答**建立在課程教材上，並且標出出處**。使用者看到「本回答參考：債券的基本概念 第 10–12 頁」，
就能自己翻回去確認。這同時解決三件事：事實正確性、可查核性，以及「這個產品憑什麼是課程助教而非
通用聊天機器人」。

技術上要補的是兩條管線：**離線灌入**（PDF/Markdown → 切塊 → 向量 → DB）與**線上檢索**
（問題 → 向量 → 取 top-3 → 注入 prompt → 發引用事件）。

---

## 2. 範圍

**IN（Epic 5 做）：**

- **`EmbeddingProvider` 抽象**（ADR-0007）：與 LLM **獨立設定**的新 provider 家族，
  含 `OpenAICompatibleEmbeddingProvider`、`MockEmbeddingProvider`、factory。
- **Schema**：新增 `documents`、`document_pages`、`document_chunks` 三張表（migration `0003`），
  並在 migration 內啟用 `vector` 擴充。
- **解析**：pdfplumber 抽純文字 + 頁碼（設計 §7.2）；**表格以 `extract_tables()` 結構化抽取**
  並序列化為 Markdown（E5-10，推翻設計 §5.1）；Markdown 來源抽 `section_title` + 內文。
- **切塊**：**合併相鄰頁**至約 500 字，記 `page_start`/`page_end`（E5-11，放寬設計 §7.2）。純函式。
- **灌入 CLI**：`backend/scripts/ingest.py`，支援 `--file` / `--dir` / `--reindex`（ADR-0006）。
- **檢索**：`RetrievalService`，純向量 + 相似度門檻，top-3（D10、ADR-0012）。
- **Prompt 注入**：`build_messages()` 多收 `chunks`，以【參考教材】區塊附在系統提示詞後。
- **引用生命週期**：SSE `citation` 事件（`API_SPEC.md` §7）→ 寫入 `messages.retrieval_sources`
  → `GET /messages` 回傳 → 前端重繪（設計 §6.1）。
- **前端引用 UI**：助理訊息下方列出出處；順手把 `chat.tsx` 拆出 `MessageList` 與
  `ConversationSidebar`。

**LATER（不在 Epic 5）：**

- **Hybrid retrieval**（向量 + 關鍵字）——兩條路線與否決理由見 ADR-0012 與本文 §13。
- **LLM 重排序**——會多一次完整模型往返，而首字延遲已是本專案最大痛點。否決理由見 ADR-0012。
- **HNSW / IVFFlat 向量索引**——語料規模不需要（設計 §7.4）。
- `chunk_type` 的 `figure_caption` / `figure_description`（`table` 已移入 IN，見 E5-10）。
- **OCR**——掃描影像 PDF 直接標 `failed` 並說明原因。
- **文件管理 HTTP 端點**——維持 ADR-0006 的「設計過、延後」。
- **評估集**——下一個 epic。本 epic 的相似度門檻因此是**未校準的估計值**（見本文 §9）。
- `routes/messages.py` 未傳 `model` 導致 `model_name` 永遠為 NULL——Epic 4 遺留的 5 行缺口，
  與 RAG 無關，不混入本 PR。

---

## 3. 決策摘要

| # | 決策 | 理由 | 影響範圍 |
|---|---|---|---|
| E5-1 | 純向量檢索 + 相似度門檻，**不做 hybrid** | 中文缺分詞器是 hybrid 的真正障礙，且無評估集無法證明收益 | ADR-0012、檢索服務 |
| E5-2 | 不建向量索引，全表掃描 | 語料僅數千 chunk，掃描為毫秒級；HNSW 是近似檢索，會引入召回率問題 | 檢索 SQL |
| E5-3 | 相似度低於門檻 → **不注入 chunk**，退回通識回答且不標引用 | 標出錯誤的引用比沒有引用更傷可信度 | 檢索服務、prompt |
| E5-4 | `page_start`/`page_end` **冗餘存在 `document_chunks`**，並**移除 `page_id`** | 引用是熱路徑，不該為取頁碼而 join；chunk 可跨頁後，單一 `page_id` FK 會指向數頁中的一頁，是誤導 | Schema |
| E5-5 | `documents.file_hash` 設 **UNIQUE** | 讓灌入的幂等性成為資料庫保證，而非僅靠應用層邏輯 | Schema |
| E5-6 | 查詢時 embedding 失敗 → **降級為無 RAG**，不中斷該輪 | 兌現 ADR-0007 的故障域隔離主張 | 檢索服務 |
| E5-7 | 灌入時 embedding 失敗 → **大聲失敗** | 半個索引會靜默降低召回率，比沒有索引更糟 | 灌入服務 |
| E5-8 | `citation` 事件發在**任何 token 之前** | 檢索已完成，無需等待；且讓 32–52 秒的等待期間畫面上就有依據可看 | SSE 生命週期 |
| E5-9 | 灌入腳本放 `backend/scripts/`，非 repo 根目錄 | 它 import service 層，需要 backend 的 uv 環境；放在套件內免除 `sys.path` 操作 | 偏離 CLAUDE.md 的目錄草圖，刻意記錄 |
| E5-10 | **表格結構化抽取**，產出 `chunk_type='table'` | 實測 33% 的頁、35% 的語料含表格；`extract_text()` 會攤平成**斷言錯誤相鄰關係**的文字——是污染而非降級。**推翻設計 §5.1** | 解析、Schema、ADR-0013 |
| E5-11 | **允許合併相鄰頁**至約 500 字，引用標頁碼範圍 | 實測每頁中位數僅 146 字，單頁作為檢索單位語意稀薄。**放寬設計 §7.2 的文字規則但滿足其理由**——「第 10–12 頁」仍是正確標註 | 切塊、Schema、ADR-0013 |
| E5-12 | **退化表格守門**：非空格子 <= 1 即退回純文字處理 | `find_tables()` 會把純文字投影片誤判為表格（實測 `note11` 第 10 頁被判成 4×5 表格，實際整段文字在單一格子裡）；誤判不損失資訊，但照表格序列化會產出只有一格的荒謬表格 | 解析 |
| E5-13 | 丟棄 < 40 字的 chunk | 浮動文字框打亂閱讀順序的碎片普遍很短，長度門檻可低成本掃掉大部分 | 切塊 |

---

## 4. Schema 變更（migration `0003`）

Migration 開頭即 `CREATE EXTENSION IF NOT EXISTS vector`。
**理由**：`docker/postgres/init/001-extensions.sql` 只在資料卷初次建立時對 `POSTGRES_DB` 執行一次，
而 `conftest.py` 另外 `CREATE DATABASE finmentor_test` 時無人為它啟用擴充。把擴充寫進 migration，
schema 的真實來源就只有一處，測試庫與 Supabase 皆成立。

### 4.1 `documents`

照 `DATABASE_SCHEMA.md` §11，套用設計 §5.3 的修正：

- **新增** `source_type TEXT NOT NULL`，值為 `pdf` 或 `markdown`
- `mime_type`、`page_count` 對 Markdown 來源允許 NULL
- **新增** `UNIQUE(file_hash)`（E5-5）

`processing_status`：`uploaded` / `processing` / `completed` / `failed` / `outdated`。
`embedding_model` / `embedding_version` / `embedding_dimension` 於完成時寫入——換模型時要能找出
哪些文件需重新索引，而非讓兩種向量空間靜默混在同一張表（ADR-0007）。

### 4.2 `document_pages`

照 `DATABASE_SCHEMA.md` §12，**刪除 `page_image_path`**（設計 §5.2）。保留 `raw_text`：存下每頁原文，
使「不重新解析 PDF 就能重新切塊」成立，直接服務下一個 epic 的切塊策略調參。

`UNIQUE(document_id, page_number)`、`CHECK(page_number >= 1)`。

### 4.3 `document_chunks`

照 `DATABASE_SCHEMA.md` §13，套用設計 §5.1 的修正，加上 E5-4、E5-10、E5-11：

- **移除 `page_id` 與 `chunk_index`**——chunk 可跨頁後兩者皆失去意義（E5-4）。
  `document_pages` 仍存在（存 `raw_text` 供重新切塊），但由 `document_id` + 頁碼關聯，
  不再有 chunk → page 的 FK。刪除由 `documents` 的 CASCADE 涵蓋。
- **新增** `page_start INTEGER NULL` / `page_end INTEGER NULL`（冗餘，引用熱路徑用）
- `sequence_index` 保留（文件內序號），`section_title` 保留（Markdown 的引用依據）
- **刪除** `bbox`
- `embedding` 定為 **`VECTOR(1024)`**（BGE-M3）
- `chunk_type` CHECK 為 `text` / `table`；`figure_caption` / `figure_description` 不實作

索引：`(document_id)`。**不建向量索引**（E5-2）。

**實作陷阱**：`metadata` 是 SQLAlchemy declarative 的保留屬性名（`Base.metadata`），
必須映射為 `chunk_metadata: Mapped[dict | None] = mapped_column("metadata", JSONB)`。

### 4.4 `messages.retrieval_sources`

欄位已存在（`0001`），型別註記從 `dict | None` 改為 `list[dict] | None`——實際存的是陣列。

每一筆的形狀：

```json
{
  "chunk_id": "uuid",
  "document_id": "uuid",
  "document_title": "ETF 基礎",
  "source_type": "pdf",
  "chunk_type": "table",
  "page_start": 10,
  "page_end": 12,
  "section_title": null,
  "preview": "ETF 是一種在證券交易所買賣的基金……",
  "similarity": 0.73
}
```

`similarity` 存下來是為了下一個 epic 校準門檻時有歷史資料可看。
引用呈現依 `source_type` 分流：`pdf` 顯示頁碼（或頁碼範圍），`markdown` 顯示 `section_title`（設計 §7.3）。

---

## 5. `EmbeddingProvider`

```python
class EmbeddingProvider(ABC):
    name: str          # 記在 document 上、用於偵錯
    model: str
    dimension: int     # 供啟動時 fail-fast 比對

    async def embed_documents(self, texts: list[str]) -> list[list[float]]: ...
    async def embed_query(self, text: str) -> list[float]: ...
    async def health_check(self) -> bool: ...
```

**為何 document 與 query 分成兩個方法**：

1. **批次與單筆的最佳化目標不同。** 灌入一次送 `EMBEDDING_BATCH_SIZE` 段追求吞吐；
   查詢只有一段，追求延遲。
2. **部分模型對兩者要求不同前綴**（如 `e5` 系列需 `"query: "` / `"passage: "`）。
   BGE-M3 不需要，但這個不對稱性**應是 provider 的內部細節，不該洩漏給呼叫者**。
   換模型時 service 層不必改動。

實作：`OpenAICompatibleEmbeddingProvider` 打 `POST /embeddings`，照 Epic 4 的模式接受
`client: httpx.AsyncClient | None` 注入參數供測試塞 `MockTransport`；`MockEmbeddingProvider`
以文字 hash 產生確定性向量；`embedding_factory.py` 依設定選擇，缺必要設定時 fail-fast。

與 LLM provider **完全獨立設定**（ADR-0007）：GPU 主機故障不應讓檢索與生成同時失效。

---

## 6. 灌入管線（離線）

```
backend/scripts/ingest.py --file knowledge/etf-basics.pdf
  └─ DocumentIngestionService.ingest_file(path, reindex=False)
       1. file_hash = sha256(檔案位元組)
       2. 比對 provider.dimension 與設定維度，不符即中止（碰 DB 之前）
       3. find_by_file_hash → 已存在且非 reindex → 跳過（幂等）
       4. INSERT documents (source_type, processing_status='processing')
       5. 解析（依 source_type 分流）
            PDF：逐頁 →
              a. page.find_tables() → extract_tables()
                 退化判斷：非空格子 <= 1 或空格子比例過高 → 不視為表格，退回純文字
                 其餘 → 壓縮格內連續空白 → 序列化為 Markdown 表格
              b. 表格 bbox 以外的區域 → extract_text() 取純文字
            Markdown：→ [(section_title, "…"), …]
       6. INSERT document_pages (page_number, raw_text)
       7. 切塊
            純文字：合併相鄰頁至 CHUNK_TARGET_CHARS，記 page_start / page_end
            表格：一表一 chunk，chunk_type='table'，不與純文字合併
            丟棄 < CHUNK_MIN_CHARS 的碎片
       8. embedding_provider.embed_documents(批次)
       9. INSERT document_chunks (embedding, page_start, page_end, chunk_type, section_title)
      10. UPDATE documents SET processing_status='completed', indexed_at,
                embedding_model/version/dimension, parser_name/version
```

**切塊參數**：`CHUNK_TARGET_CHARS=500`、`CHUNK_MIN_CHARS=40`。

實測語料每頁中位數僅 146 字（本文 §14），所以**切塊的動作是「合併」而非「切分」**：把相鄰頁
累加到約 500 字為止，記下 `page_start` / `page_end`。697 個非空頁預估產出約 230 個純文字 chunk。
中文約 1 字 0.7 token，500 字約 350 token，top-3 約 1050 token——加上系統提示詞與 6 則歷史，
落在設計 §11.5 所稱「真實 prompt 約 4000 token」的量級。

**沒有 overlap 參數。** 初稿的 `CHUNK_OVERLAP_CHARS=80` 是為了避免概念正好被切在邊界，
但這個語料的 p90 僅 334 字，切分動作幾乎不發生，重疊永不觸發。
移除它比留一個永不生效的參數誠實。

**表格不與純文字合併**：一張表自成一個 chunk。表格的語意是自我完備的，
混入前後頁的條列只會稀釋它。

**兩個已驗證的實作細節**（本文 §14.2）：

1. **退化表格要守門。** `find_tables()` 會誤判純文字投影片。誤判時資訊不會遺失
   （整段文字落在單一格子裡），但照表格序列化會產出只有一格的表格。
   判斷條件取「非空格子 <= 1」，命中即當純文字處理（E5-12）。
2. **格內要壓縮連續空白。** `extract_tables()` 保留了原始換行造成的空白，
   例如「流 動性佳」。序列化前以 `" ".join(cell.split())` 正規化。

**ADR-0006 的要求**：CLI 與（延後的）HTTP 端點共用同一個 `DocumentIngestionService`，
因此該 service 不得知道自己是被 CLI 呼叫的——不印進度、不讀 `argv`、不呼叫 `sys.exit`。

**本機執行即可完成灌入，不需開啟雲端 GPU**（ADR-0006 的既有性質）。

---

## 7. 檢索與 prompt 注入（線上）

```sql
SELECT c.id, c.content, c.chunk_type, c.page_start, c.page_end, c.section_title,
       d.id AS document_id, d.title, d.source_type,
       1 - (c.embedding <=> :query_vec) AS similarity
FROM document_chunks c
JOIN documents d ON d.id = c.document_id
WHERE d.processing_status = 'completed'
  AND 1 - (c.embedding <=> :query_vec) >= :threshold
ORDER BY c.embedding <=> :query_vec
LIMIT :top_k
```

`<=>` 是 pgvector 的餘弦距離運算子。`JOIN documents` 的作用是排除 `outdated` 與 `failed`
文件的 chunk；在數千列的規模下成本可忽略。

接進 Epic 4 既有的生命週期：

```
prepare_turn
    載入 profile、載入最近 6 則歷史
    retrieval_service.retrieve(content)            ← 新增
    build_messages(profile, history, content, chunks)
    INSERT user message、INSERT assistant message (pending)
串流
    yield "start",    {user_message_id, assistant_message_id}
    yield "citation", {...} × 最多 3                ← 新增（E5-8）
    yield "token",    … （不變）
    UPDATE assistant SET content, status, retrieval_sources   ← 新增
    yield "metadata" / "done"
```

**chunks 注入位置**：附在系統提示詞後，作為獨立區塊。

```
【參考教材】以下段落取自課程教材，回答時優先依據它們；
若教材內容不足以回答，依你的通識回答即可，不要編造教材內容。
[1] …
[2] …
```

放系統提示詞而非使用者訊息，因為模型應把它當背景資料而非使用者的話，且這樣最後一則訊息
仍是問題本身（模型對末則訊息的注意力最強）。歷史是從 DB 載入的乾淨 `content`，
因此教材區塊不會污染後續輪次。

**關鍵性質**：`chunks` 為空時，prompt 與 Epic 4 **逐字相同**。
「檢索未命中」這條路徑的行為即是已驗證過的 Epic 4 行為，零回歸風險（本文 §10 有對應測試）。

---

## 8. 前端

- `ChatEvent` 聯集新增 `{ event: "citation"; data: Citation }`；Zod schema 同步。
- `MessageDTO.retrieval_sources` 解析後渲染，使重新整理後引用不消失（設計 §6.1）。
- 助理訊息下方列出出處：`pdf` 顯示「《標題》第 N 頁」，跨頁時顯示「《標題》第 N–M 頁」；
  `markdown` 顯示「《標題》§ 章節」。
- **針對性重構**：`chat.tsx` 現為 300 行、承擔四項職責，而本 epic 還要再加 citation 狀態。
  拆出 `MessageList` 與 `ConversationSidebar`，`chat.tsx` 僅留串流協調。
  不觸碰 hooks 或其他元件。

---

## 9. 錯誤處理

| 情境 | 行為 | 理由 |
|---|---|---|
| **查詢時** embedding 服務不可用 | `RetrievalService` 內部捕捉，記 log，**回傳空清單**；該輪照常生成 | 兌現 ADR-0007 的故障域隔離（E5-6）。有對應測試 |
| **灌入時** embedding 服務不可用 | `processing_status='failed'`、寫 `processing_error`、腳本非零退出 | 半個索引會靜默降低召回率（E5-7） |
| 維度不符（provider 回 768，欄位 1024） | **碰 DB 之前**比對 `provider.dimension` 即中止 | 否則會在解析完、文件列已建後才於首筆 INSERT 爆錯 |
| 單頁抽取為空（掃描影像） | 跳過該頁，`document_pages.processing_status='failed'` | 常態，不應中斷整份文件 |
| 整份文件皆空 | 文件標 `failed`，`processing_error` 寫「可能為掃描影像，MVP 不做 OCR」 | 這是設計 §7.2 實測 pdfplumber 品質時最可能撞到的狀況，錯誤訊息要直接給出答案 |
| 重複灌入同一檔案 | `file_hash` 命中即跳過，除非 `--reindex` | 幂等；`--reindex` 刪 pages（CASCADE 帶走 chunks）重建並 `version + 1` |
| 檢索到 `outdated` 文件的 chunk | SQL 以 `d.processing_status = 'completed'` 過濾 | 見本文 §7 |

**不新增對外錯誤碼**：查詢時的 embedding 失敗是靜默降級，永不成為客戶端可見的錯誤，
故 `API_SPEC.md` §3 的錯誤碼分類不變。

---

## 10. 測試策略

`EMBEDDING_PROVIDER=mock` 必須在 `conftest.py` 固定，與 Epic 4 的 `LLM_PROVIDER=mock` 並列——
Epic 4 曾因漏了這一行而讓測試默默打到真模型，跑了 133 秒。
`_MUTABLE_TABLES` 加入 `documents, document_pages, document_chunks`，否則灌入測試的資料會漏到下一個測試。

**Test-first（CLAUDE.md 要求的關鍵邏輯）：**

| 測試 | 為何關鍵 |
|---|---|
| 切塊：合併至目標長度、**正確記錄 `page_start`/`page_end`**、丟棄 < 40 字碎片、空輸入→無 chunk | 純函式，測試極便宜；而頁碼範圍是引用正確性的根基 |
| 表格序列化：一表一 chunk、`chunk_type='table'`、不與純文字合併 | E5-10 影響 35% 的語料，是本 epic 最大的正確性風險 |
| **退化表格**：非空格子 <= 1 的偵測結果走純文字路徑，不產出 `table` chunk | E5-12；`find_tables()` 的誤判是實測確認的常態，不是假想情境 |
| 相似度低於門檻 → 回空清單 | E5-3 的決定，無測試即僅是口頭承諾 |
| embedding 失敗 → 降級為無 RAG，**該輪仍完成** | **證明** ADR-0007 的主張，而非只是寫了一份 ADR |
| `build_messages` 無 chunks 時輸出與 Epic 4 **逐字相同** | 把「零回歸」從聲稱變為驗證 |
| 同一檔案灌兩次 → 一份 document、N 個 chunk（非 2N） | 幂等性，與 Epic 4 的 `client_message_id` 同類問題 |
| `retrieval_sources` 寫入後 `GET /messages` 讀得回來 | 設計 §6.1 的理由：重新整理後引用不能消失 |
| `OpenAICompatibleEmbeddingProvider` 配 `httpx.MockTransport` 罐頭回應 | 照 Epic 4 provider 測試模式，零網路（CLAUDE.md） |

**如何在無 GPU 下測門檻**：`MockEmbeddingProvider` 以 hash 產生確定性向量，不同字串近乎正交，
使一般測試可重現且可區分。但**需要精確控制相似度的門檻測試，直接把手工向量種進
`document_chunks.embedding`**——例如存 `[1,0,0,…]`、查詢用 `[0,1,0,…]`，餘弦相似度即精確為 0。
測試控制的是數字本身，而非去猜 mock 會產生什麼。

**門檻預設值的誠實說明**：`RETRIEVAL_SIMILARITY_THRESHOLD=0.5`。
BGE-M3 的餘弦相似度在相關配對上典型落在 0.5–0.8，不相關的中文文本因語言與領域重疊
通常仍有 0.3–0.45，故 0.5 是合理起點——**但它未經量測**。校準需要評估集（下一個 epic）。
本文件明確將其標為未校準的估計值，而不讓一個無根據的魔術數字看起來像有根據的決定。

---

## 11. 設定

```
EMBEDDING_PROVIDER=mock|openai_compatible
EMBEDDING_BASE_URL=http://localhost:11434/v1
EMBEDDING_MODEL=bge-m3
EMBEDDING_API_KEY=
EMBEDDING_DIMENSION=1024
EMBEDDING_TIMEOUT_S=60
EMBEDDING_BATCH_SIZE=64

RETRIEVAL_TOP_K=3
RETRIEVAL_SIMILARITY_THRESHOLD=0.5

CHUNK_TARGET_CHARS=500
CHUNK_MIN_CHARS=40
```

新增依賴：`pdfplumber`（MIT；PyMuPDF 為 AGPL，會要求本專案同樣以 AGPL 釋出，而本 repo 將公開
作為作品集——見設計 §7.2）、`pgvector`（SQLAlchemy 的 `Vector` 型別）。

`knowledge/` 目錄建立；`.gitignore` 已有 `knowledge/**/*.pdf`，教材原始檔不進 git。

---

## 12. 完成定義

1. `uv run alembic upgrade head` 在乾淨資料庫與 `finmentor_test` 上皆成功，含 `vector` 擴充。
2. `backend/scripts/ingest.py --dir knowledge/` 把真實課程 PDF 灌進資料庫，
   `documents.processing_status='completed'`，`document_chunks` 有列且 `embedding` 非空。
3. 重跑同一指令為 no-op（幂等）；`--reindex` 重建且 `version` 遞增。
4. 在前端提一個教材涵蓋的問題：助理回答出現引用，且**引用在首個 token 之前就顯示**。
5. 重新整理頁面，引用仍在（來自 `retrieval_sources`）。
6. 提一個教材未涵蓋的問題：**無引用**，回答照常產出（門檻生效）。
7. 關閉 embedding 服務後提問：仍得到回答、無引用、後端有 log（故障隔離）。
8. 全測試綠燈，且**測試全程無網路、無 GPU**。
9. pdfplumber 抽取品質**已於 2026-10-10 實測完成**（本文 §14）——結論是 pdfplumber 夠用，
   **不需要 PyMuPDF，因此設計 §7.2 預留的 AGPL 權衡不會發生**。
10. 抽查三個含表格的 chunk（`note5.1` 第 2 頁、`note11`、`note7`），確認表格被序列化為
    可讀的 Markdown，而非斷言錯誤相鄰關係的攤平文字。

---

## 13. 已知限制與延後項

**Hybrid retrieval** 分兩條成本相差一個數量級的路線，皆延後至評估集之後：

1. **BGE-M3 原生 sparse**（低成本）。BGE-M3 的 M3 指 Multi-Functionality、Multi-Linguality、
   Multi-Granularity；它原生就能同時輸出 dense 向量、**模型自學的 sparse 詞彙權重**、
   以及 ColBERT 式多向量——**不需要外部中文分詞器**。障礙在於 ADR-0007 選的 Ollama
   OpenAI-compatible 介面**只回傳 dense 向量**；要取得 sparse 那一半需直接使用 `FlagEmbedding`，
   而那會戳破「embedding 只透過 provider 抽象存取」這條界線。
   **真實狀況是：模型做得到，我們選的服務路徑沒有曝露這個能力。**
2. **Postgres 全文檢索 + jieba**（高成本）。Postgres 內建分詞器不懂中文，會把整串 CJK
   當成單一 token，使全文檢索那一半失效；需 `zhparser` 或 `pg_bigm` 擴充，而 **Supabase
   兩者皆不提供**。替代路線是在 Python 端以 jieba 分詞後寫入 `tsvector` 欄位，代價是
   第二套索引要在灌入時同步維護、詞典要自行補金融詞（否則「內扣費用」會被切成「內」「扣」「費用」）、
   以及兩套索引不一致時的除錯。

兩者皆以**評估集為先決條件**——沒有評估集就無法證明改善，只能憑感覺（設計 §10 的原話：
「調整切塊策略或 top-k 時，能量化影響而非憑感覺」）。

**純 dense 檢索的已知弱點**（寫下來以免日後誤以為是 bug）：embedding 的工作是壓縮語意，
因此「0050」「0056」「006208」在向量空間中極度接近——它們語意上確實都是「台股 ETF 代號」。
使用者問 0056 時，檢索可能回傳講 0050 的段落。**壓縮語意的能力就是遺失精確字面的原因**，
是同一機制的兩面。緩解手段即上述 hybrid 路線 1。

**首字延遲 32–52 秒**（Epic 4 遺留）：本 epic 不解決，但 E5-8 讓引用在等待期間即可見，
使等待變成有內容的等待。

---

## 14. 語料實測結果（2026-10-10）

以丟棄式腳本對 `knowledge/` 的 11 份課程 PDF 實測 pdfplumber，用來驗證設計 §7.2 預留的
「若中文抽取品質不足，再重新評估 PyMuPDF」。**結論：pdfplumber 夠用，AGPL 權衡不發生。**
但實測同時推翻了本文初稿的兩項決定（E5-10、E5-11），記錄於此作為那兩項的證據基礎。

### 14.1 `extract_text()` 的規模與問題

#### 規模

| 指標 | 值 |
|---|---|
| 檔案 / 總頁數 | 11 / 775 |
| 抽出總字數 | 124,839 |
| 近乎空白頁（< 20 字） | 78（10.1%） |
| 非空頁 | 697 |
| 每頁字數（非空）中位數 / 平均 / p90 / 最大 | **146** / 178 / 334 / 823 |

### 三項發現

1. **不是掃描影像，中文完整。** 純文字投影片抽得乾淨可用，無亂碼。
2. **每頁字數遠低於初稿假設。** 初稿的 `CHUNK_MAX_CHARS=400` 在 p90 僅 334 字的語料上
   幾乎永不觸發——初稿是按「PDF 教材是文件」估的，但這些教材是**投影片**。
   真正的問題是反向的：單頁太小，不足以當檢索單位。→ E5-11。
3. **表格會被攤平成斷言錯誤相鄰關係的文字。** `extract_text()` 按視覺行序輸出，
   欄位交錯。實測 `note5.1` 第 2 頁，維度名稱出現在它自己的說明之後，
   且「投資等級公司債 ETF」被切成兩半分屬不同行。這不是「失去表格結構」，
   是產出會被 LLM 當事實讀的錯誤內容。→ E5-10。

含表格的比例：

| 範圍 | 值 |
|---|---|
| 含表格的非空頁 | 230 / 697（**33%**） |
| 含表格頁的文字量 | 42,956 / 124,338 字（**35% 的語料**） |
| 最嚴重的檔案 | `note5.1` 82%、`note11` 75%、`note7` 71%、`note6.1` 43% |

**一個保留**：`find_tables()` 會把對齊的投影片版面誤判為表格，所以 33% 是**上界**。
即使打對折仍是材料級的量，故 E5-10 成立。

### 次要發現（接受，不處理）

浮動文字框會打亂閱讀順序。`note6` 第 10 頁的直立文字框「常用的股票評價模型:」
與條列交錯成無法閱讀的片段。這類沒有便宜的修法，但**它們普遍很短**（該頁 31 字），
因此 `CHUNK_MIN_CHARS=40`（E5-13）可低成本掃掉大部分。

### 14.2 `extract_tables()` 的驗證（表格可用）

§14.1 證明 `extract_text()` 會弄壞表格，但**沒有**證明 `extract_tables()` 救得回來——
那是決定 E5-10 是否可行的關鍵，故另行實測。

**真表格：完整救回。** 對 §14.1 認定最糟的兩頁實測：

| 頁 | 結果 |
|---|---|
| `note5.1` 第 2 頁 | 5 列 × 3 欄，對齊正確。維度名稱回到自己的說明旁，「投資等級公司債 ETF」不再被切半 |
| `note5.1` 第 4 頁 | 4 列 × 3 欄，對齊正確。`00687B` 正確對應「管理費約 0.21%」 |

對照 §14.1 的攤平輸出，**錯誤相鄰關係全部消失**。E5-10 可行。

**但 `find_tables()` 會誤判。** `note11` 第 10 頁被判定為 4 列 × 5 欄的表格，
實際上是一張純文字投影片：整段文字落在單一格子裡，其餘 3 列全空。
**資訊沒有遺失**，但照 Markdown 表格序列化會產出只有一格的荒謬表格。
→ E5-12 的退化守門即為此而設，判斷條件取「非空格子 <= 1」。

這也是 §14.1 所稱「33% 是上界」的具體證據。

**格內空白殘留**：`extract_tables()` 保留原始換行造成的空白（「流 動性佳」、
「管理費屬中低水 準」）。序列化前以 `" ".join(cell.split())` 正規化即可。
