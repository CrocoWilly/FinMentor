# Epic 2 設計文件 — 認證與資料基礎

日期：2026-07-27
狀態：已核可
前置文件：`docs/superpowers/specs/2026-07-22-finmentor-mvp-design.md`(MVP 總設計,優先)、
`DATABASE_SCHEMA.md`、`API_SPEC.md`、`docs/adr/0003-auth-supabase.md`、
`docs/adr/0010-ownership-in-service-layer.md`

本文件記錄 Epic 2 的設計收斂。凡與基線規格衝突,以 MVP 總設計文件與本文件為準。

---

## 1. 這個 epic 解決什麼

Epic 1 交付了地基,但**沒有身分、沒有持久化**——聊天端點是匿名且無狀態的。

Epic 2 補上**資料基礎與身分層**:真實的 Supabase 登入、可驗證的使用者身分、學習
profile 的 onboarding、以及對話 CRUD。這是使用者第一次能**擁有**資料的切片,也是
ADR-0010「擁有權於 service 層強制」第一次被端到端驗證的地方。

範圍**止於串流寫入訊息之前**——SSE 與持久化的融合是 Epic 3。

> MVP 總設計 §14 週 2 另含評估集、模型選型實測、安全護欄。那些屬 LLM 品質軌,需
> 真實模型,**與本文件無關**,另開 spec。

---

## 2. 鎖定的決策

| # | 決策 | 理由 |
|---|---|---|
| E2-1 | **範圍 = 認證 + Profile + 對話 CRUD**;無訊息寫入路徑(Epic 3) | 自然的「資料基礎」單元,止於串流前 |
| E2-2 | `messages` **只建表、不建端點** | 讓對話子系統的 migration 完整、cascade 正確;讀取端點在無資料時無意義,寫入=串流(Epic 3) |
| E2-3 | **現在就接真實 Supabase(美國 region)+ `FakeVerifier` 測試接縫** | 真實登入可 demo;接縫保證測試離線且確定性。Supabase 為美國公司,符合「僅信任美國託管」約束 |
| E2-4 | **只建 5 張表**,之後每個 epic 加自己的 migration | YAGNI;`alembic history` 呈現 schema 漸進演化 |
| E2-5 | **身分解耦**:`public.users.id` 不對 `auth.users` 下外鍵 | 測試庫是純 Postgres,無 `auth` schema;migration 必須兩庫皆可跑。詳見 ADR-0011 |
| E2-6 | **Profile API = `GET` + `PUT`**(建立或整份覆寫) | 一人一份、三欄一起送;冪等、免衝突碼、onboarding 與編輯同端點。精修 API_SPEC 的 `GET`+`PATCH` |
| E2-7 | **連線池**:指向 Supavisor transaction 埠 + 關閉 psycopg3 自動 prepared statement | 佐證 MVP §11.4 失敗模式;成本極低 |

---

## 3. 架構

延續 Epic 1 的 **API → Service → Repository → DB** 四層,新增兩塊:**認證接縫**與
**資料持久層**。

```
backend/app/
├── auth/            認證接縫(比照 providers/ 工廠模式)
│   verifier.py(AuthVerifier ABC + AuthenticatedUser)
│   supabase.py(SupabaseVerifier)  fake.py(FakeVerifier)  factory.py
├── db/base.py       DeclarativeBase(Alembic 的 metadata 來源)
├── db/models/       一張表一個檔:user / learning_profile / topic / conversation / message
├── repository/      只碰 SQL:user / profile / conversation / message
├── service/         商業規則 + 擁有權:user / profile / conversation
├── schemas/         Pydantic DTO:profile / conversation
├── api/deps.py      get_current_user 依賴(驗 token → upsert users → current_user_id)
└── api/routes/      profile.py / conversations.py
alembic/             env.py(只管 public schema)+ versions/
```

**三個關鍵設計理由:**

1. **認證接縫 = 工廠模式再用一次**。`AuthVerifier` 之於 `Supabase`/`Fake`,同
   `LLMProvider` 之於 `OpenAICompatible`/`Mock`。切換靠環境變數,不靠改碼。
2. **`get_current_user` 是擁有權模型的單一入口**。任何需登入的 route 宣告它,
   FastAPI 在進 handler 前自動「驗 token → upsert users → 回 `current_user_id`」。
   `current_user_id` **只從驗過的 token 來,永不從 body 來**(API_SPEC §12.4)。
3. **一張表一個 model、repo 只碰 SQL、service 放規則**。擁有權檢查固定在 service 層,
   route 完全不碰規則。

---

## 4. 資料表(照 `DATABASE_SCHEMA.md` + MVP §5 修正)

- **users** — `id`(UUID PK,= Supabase auth id,**無外鍵**)、`email`(唯一)、
  `display_name`、時間戳。由後端 upsert 建立(ADR-0003)。
- **learning_profiles** — `user_id`(FK→users CASCADE)、`experience_level`、
  `learning_goal`、`preferred_style`(enum 照 API_SPEC §5.1)、`UNIQUE(user_id)`。
- **topics** — `slug`(唯一)、`name`、`description`、`difficulty`、
  **`order_index`(§5.4 新增)**;種入 11 筆課程主題(依 §5.4 順序)。
- **conversations** — `user_id`(FK→users CASCADE)、`title`、`title_source`、
  `model_provider`/`model_name`(可空,伺服器決定,§6.3)、`summary`、`deleted_at`
  (軟刪除)、**部分索引 `(user_id, updated_at DESC) WHERE deleted_at IS NULL`(§5.7)**。
- **messages** — `conversation_id`(FK→conversations CASCADE)、`client_message_id`、
  `role`、`content`、`status`、`topic_id`(FK→topics SET NULL)、`retrieval_sources`
  JSONB、計量欄位、**`UNIQUE(conversation_id, client_message_id)`(§5.6)**。僅建表。

### Migration 切法(依相依順序)

```
0001_identity_and_profile   users, learning_profiles
0002_topics_seed            topics + 種入 11 筆課程主題(冪等)
0003_conversations          conversations, messages
```

切三個小 migration 而非一個大的,讓 `alembic history` 對應開發脈絡
(身分 → 主題 → 對話子系統)。

---

## 5. API

**Profile / Onboarding**(精修 API_SPEC §5,見 E2-6):
```
GET  /api/learning/profile     取得;無 → 404(前端據此判斷是否 onboarding)
PUT  /api/learning/profile     建立或整份覆寫(onboarding 送出、之後編輯共用)
```

**對話 CRUD**(照 API_SPEC §6):
```
POST   /api/conversations            建立(伺服器決定模型,body 只收 title)
GET    /api/conversations?limit&cursor   列表(cursor 分頁、updated_at DESC、排除已刪)
GET    /api/conversations/{id}       取單筆(非本人 → 404)
DELETE /api/conversations/{id}       軟刪除,回 204
```

**不新增登入/取得使用者端點**:users upsert 在 `get_current_user` 內發生,前端用
`GET profile` 的 404 判斷是否需要 onboarding(免做 `/api/me`)。

### 錯誤處理

全站單一錯誤格式(API_SPEC §3),由**全域例外處理器**統一翻譯;service 只丟領域例外。

| 情況 | HTTP | code |
|---|---|---|
| 無/無效/過期 token | 401 | `UNAUTHORIZED` |
| 欄位缺漏、enum 非法 | 422 | `VALIDATION_ERROR` |
| 對話不存在或非本人 | 404 | `CONVERSATION_NOT_FOUND` |
| profile 未建就 GET | 404 | `RESOURCE_NOT_FOUND` |
| 未預期內部錯 | 500 | `INTERNAL_ERROR` |

- **`request_id`**:middleware 每請求產生,塞入每個錯誤回應,供 log 定位。
- **絕不外洩**:500 只回 `INTERNAL_ERROR` + `request_id`,堆疊只進後端 log(§12.6)。
- **非本人查詢回「找不到」而非「無權限」**,避免洩漏資源存在性。

---

## 6. 連線池(MVP §5.11 落地)

Supabase 直連連線數上限低(免費約 60)。後端經 **Supavisor(pgBouncer)transaction
mode** 連線,以少數真連線多工承載大量前端連線,對應 MVP §11.4「連線耗盡 → 全站失效」
的對策。

transaction mode **不支援 server-side prepared statement**(下一個交易可能落在別條連線
上),而 psycopg3 預設會自動 prepare,故須關閉(`prepare_threshold=None`)。app 端連線池
保持小,因伺服器端已多工。本地 Docker 為直連,但沿用同組設定以保持「開發 = 正式」行為。

---

## 7. 前端

```
lib/supabase/client.ts   Supabase 瀏覽器 client(@supabase/ssr)
app/login/page.tsx       Google + email 登入
lib/api.ts               呼叫後端前附加 token、解析標準錯誤格式(單一入口)
middleware.ts            兩道門:沒登入→/login;有 session 但 GET profile 404→/onboarding
app/onboarding/page.tsx  三題精靈(三個 enum),Zod 前端驗證(後端仍再驗)
```

Epic 1 的聊天頁移到保護路由後,**不動其串流邏輯**(Epic 3);對話列表側欄留 Epic 3。

---

## 8. 測試策略

**先寫測試(紅→綠→重構)** 的關鍵邏輯:

- 對話擁有權:非本人 get/list → 找不到,不洩漏存在性
- `user_id` 只從 token 來,body 塞別人 id 無效
- users upsert 冪等:重複請求不建重複列
- 一人一份 profile(`UNIQUE(user_id)` 擋第二次建立)
- 軟刪除過濾:已刪對話不出現在列表/單筆
- cursor 分頁:新增資料不跳筆、不重複
- token 驗證:無/無效/過期 → 401
- profile enum 非法值 → 422

**不先寫測試**:login 頁、onboarding 樣式、middleware 接線。

**基礎設施**:conftest 開指向 Docker 測試庫的 engine,**先跑 Alembic migration** 建 schema,
每測試包在交易中並於結束 rollback;`FakeVerifier` 發測試 token;沿用 Epic 1 的 httpx
ASGITransport client。測試庫為 Docker Postgres + pgvector,絕不用 SQLite。

---

## 9. 完成定義

- 8 項關鍵測試(§8)全綠,pytest 輸出附於 transcript。
- `alembic upgrade head` / `downgrade base` 於測試庫乾淨往返;`alembic history` 顯示 3 個
  revision;topics 表有 11 筆種子資料。
- `ruff check` 乾淨;`pnpm build` 成功。
- 手動端到端:登入 → onboarding → 進站;建立/列出/刪除對話;他人無法取得本人對話 id
  (404);body 偽造 `user_id` 無效。
