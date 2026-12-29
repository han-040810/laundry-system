# 宿舍洗衣房即時狀態與排隊系統

以原有 `laundry.html` 畫面為基礎改寫的課程專題。前端保留洗衣機卡片、床號、運轉時間選擇、倒數、提示音、排隊視窗與取衣操作；Python FastAPI 負責驗證與業務規則；PostgreSQL 保存多人共用狀態及歷史紀錄。

> 資料庫採用 PostgreSQL（開源）。MySQL Community Server 也有 GPL 開源版本；此專案改用 PostgreSQL，是為了使用一套免費、成熟且支援交易鎖的開源資料庫。

## 目錄

- [系統架構](#系統架構)
- [功能](#功能)
- [技術與專題範圍](#技術與專題範圍)
- [安裝與啟動](#安裝與啟動)
- [使用說明](#使用說明)
- [API 一覽](#api-一覽)
- [資料庫設計](#資料庫設計)
- [GitHub Actions 測試](#github-actions-測試)
- [常見問題](#常見問題)
- [限制與安全說明](#限制與安全說明)

## 系統架構

```text
手機 / 電腦瀏覽器
  HTML + Tailwind CSS + JavaScript
  顯示機器、輸入床號、送出操作、依伺服器時間更新倒數
                 │ HTTP / JSON，每 3 秒輪詢
                 ▼
Python FastAPI
  API 路由 → 服務層（驗證、排隊、計時、操作憑證） → SQLAlchemy ORM
                 │ PostgreSQL 交易與 SELECT ... FOR UPDATE
                 ▼
PostgreSQL
  machines、queues、usage_records、operation_events
```

前端不自行決定誰能使用機器。所有開始、排隊、取消與釋出規則由後端判斷；資料庫保存狀態與結束時間。不同裝置開啟同一個 FastAPI 網址後，輪詢機器狀態和事件，以約 3 秒的間隔查詢；實際更新時間受網路與伺服器負載影響。

## 功能

- 顯示兩台洗衣機與一台烘乾機狀態：閒置、運轉中、待取衣。
- 依機器種類選擇運轉時間：洗衣機 30/35/40/45/50 分鐘；烘乾機 20/40/60/80/120 分鐘。
- 床號格式檢查（例如 `123-1`）；每台機器最多五位排隊者。
- 依登記時間與流水號排隊；機器釋出後保留五分鐘給第一順位，逾時自動通知下一順位。
- 結束時間由後端保存，畫面倒數不會因重新整理歸零；後端在查詢或操作時更新到期狀態。
- 完工、順位通知跨裝置輪詢；保留原本的提示音和「模擬快轉至完工」展示操作。
- 使用歷史紀錄，包括開始、預計結束及實際取衣時間。
- 不使用會員登入；開始/排隊時產生隨機操作憑證，僅雜湊存於資料庫，並留在執行該操作的瀏覽器。取消排隊與確認取衣需提供憑證。

## 技術與專題範圍

- 前端：HTML、CSS、JavaScript、Fetch API、Tailwind CSS CDN。
- 後端：Python 3.10+、FastAPI、Pydantic、SQLAlchemy 2。
- 資料庫：PostgreSQL 16+；透過 Psycopg 3 連線。
- 同步方式：每 3 秒 HTTP 輪詢，不使用 WebSocket。
- 交易：同一台機器的開始、排隊及取衣操作先鎖住機器資料列，再驗證與修改，避免兩位使用者同時取得同一台機器。
- GitHub Actions：push 或 pull request 時啟動 PostgreSQL 服務並執行 API 整合測試。

這個範圍適合資料庫與程式設計課程專題，涵蓋關聯式資料表、外鍵、查詢排序、交易、列鎖、REST API、前後端串接及跨裝置同步。

## 安裝與啟動

### 需求

- Python 3.10 以上
- Docker Desktop（建議方式）或 PostgreSQL 16 以上
- Git（從 GitHub 取得專案時需要）

### 方法 A：Docker 啟動 PostgreSQL，Python 啟動應用程式

在專案根目錄執行：

```powershell
docker compose up -d db
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
$env:DATABASE_URL = 'postgresql+psycopg://laundry:change-me@127.0.0.1:5432/laundry_db'
uvicorn backend.main:app --host 0.0.0.0 --port 8000 --reload
```

瀏覽器開啟 <http://localhost:8000>。API 文件位於 <http://localhost:8000/docs>，健康檢查為 <http://localhost:8000/api/health>。

停止應用程式按 `Ctrl+C`；停止資料庫執行 `docker compose down`。資料庫資料存在 Docker volume，重啟不會清除。若要重置展示資料，可以先停止服務，再執行 `docker compose down -v`；此操作會刪除本機資料庫內容。

### 方法 B：使用已安裝的 PostgreSQL

建立資料庫和帳號（使用有建立角色/資料庫權限的 PostgreSQL 帳號）：

```sql
CREATE USER laundry WITH PASSWORD '請換成自己的密碼';
CREATE DATABASE laundry_db OWNER laundry;
```

建立虛擬環境並安裝套件：

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
$env:DATABASE_URL = 'postgresql+psycopg://laundry:密碼@127.0.0.1:5432/laundry_db'
uvicorn backend.main:app --host 0.0.0.0 --port 8000 --reload
```

應用程式首次啟動會建立 ORM 定義的資料表，並在缺少時新增三台預設機器。`database/schema.sql` 可用於人工建立相同資料表；執行它之前，請先建立資料庫並連入 `laundry_db`。

### 同一個區域網路讓手機連線

1. 讓手機和執行 FastAPI 的電腦連接同一個 Wi-Fi / 區域網路。
2. 啟動指令使用 `--host 0.0.0.0`。
3. 查出電腦區域網路 IP（Windows 可執行 `ipconfig`），例如 `192.168.1.20`。
4. 手機開啟 `http://192.168.1.20:8000`。若連不上，請確認作業系統防火牆允許 TCP 8000。

GitHub 用來保存原始碼並執行 Actions 自動測試；它不會因為上傳程式碼就自動提供 FastAPI/PostgreSQL 網站。若要讓不同網路的裝置使用，需將應用程式和資料庫部署到可連線的主機，並設定 HTTPS 及安全的資料庫密碼。

## 使用說明

1. 開啟網頁，在「選擇機器」選洗衣機或烘乾機，並挑選運轉時間。
2. 輸入床號（例：`101-1`）後按「開始計時並公開狀態」。伺服器成功登記後，其他裝置會在輪詢後看見狀態。
3. 若機器忙碌，按機器卡片中的「我要排隊這台」，輸入床號並加入。閒置機器有排隊者時會保留給第一順位。
4. 第一順位須在保留期限內前往機器並以自己的床號啟動；逾時後系統略過該順位並保留給下一位。
5. 倒數完成後，登記這次使用的瀏覽器可按「已取衣 / 釋出機器」。有排隊者時，後端會通知下一順位。
6. 歷史紀錄可查詢 `GET /api/machines/history`；各 API 可在 `/docs` 互動操作。

「模擬快轉至完工」用來課堂展示，不會真的縮短硬體洗衣時間；它會把該機器結束時間調至約 3 秒後。

## API 一覽

所有資料以 JSON 傳送。狀態衝突回覆 HTTP 409；欄位格式錯誤回覆 422；操作憑證錯誤回覆 403。

| 方法 | 路徑 | 說明 |
| --- | --- | --- |
| `GET` | `/api/health` | 服務健康檢查 |
| `GET` | `/api/machines` | 機器狀態、剩餘秒數與目前排隊名單 |
| `POST` | `/api/machines/{id}/start` | 開始使用；JSON：`{"bed_no":"101-1","duration_minutes":40}` |
| `POST` | `/api/machines/{id}/release` | 確認取衣；標頭 `X-Operation-Token` |
| `POST` | `/api/machines/{id}/fast-forward` | 展示用快轉；需機器操作憑證 |
| `GET` | `/api/machines/{id}/queues` | 查看該機器排隊順位 |
| `POST` | `/api/queues` | JSON：`{"machine_id":"washer1","bed_no":"101-1"}` |
| `DELETE` | `/api/queues/{queue_id}` | 取消本人排隊；標頭 `X-Operation-Token` |
| `GET` | `/api/machines/history` | 最近 100 筆使用紀錄 |
| `GET` | `/api/machines/events?after=0` | 輪詢指定事件編號之後的通知 |
| `GET` | `/docs` | FastAPI 互動式 API 文件 |

開始使用/排隊成功時，回應會包含 `operation_token`。前端把它存入建立該操作的瀏覽器分頁 `sessionStorage`，每次受保護操作用 `X-Operation-Token` 傳回；後端會確認憑證屬於該筆操作，資料庫只保存 SHA-256 憑證雜湊。關閉分頁後需重新建立排隊操作才能取得新的憑證。本機端憑證不是校園身份驗證，若要確認操作者真實學籍仍需接校方 SSO。

## 資料庫設計

| 資料表 | 主要欄位 | 用途 |
| --- | --- | --- |
| `machines` | 機器編號、名稱、類型、狀態、床號、開始/結束時間、保留期限、操作憑證雜湊 | 每台機器的目前狀態 |
| `queues` | 排隊編號、機器外鍵、床號、登記時間、狀態、憑證雜湊 | 排隊順位與取消/完成狀態 |
| `usage_records` | 紀錄編號、機器外鍵、床號、開始/預計完成/取衣時間 | 使用歷史 |
| `operation_events` | 事件編號、機器外鍵、類型、訊息、建立時間 | 讓輪詢中的不同裝置取得完工與排隊通知 |

排隊順位按 `queue_time, queue_id` 排序，不另外保存順位。時間欄位以 UTC 存為 PostgreSQL `TIMESTAMP WITHOUT TIME ZONE`，API 回傳 UTC ISO 8601 時間。

## GitHub Actions 測試

`.github/workflows/tests.yml` 會在每次 push 和 pull request 時自動：

1. 啟動 PostgreSQL 16 測試服務。
2. 安裝 `requirements.txt` 套件。
3. 執行 `pytest -q`，測試機器查詢、時間驗證、排隊順序、操作憑證及取衣歷史。

上傳專案後，前往 GitHub repository 的 **Actions** 分頁查看工作流程。綠色勾號代表該次 API 整合測試通過；紅色叉號可點入查看失敗步驟與日誌。也可在本機啟動 PostgreSQL 後執行：

```powershell
docker compose exec db createdb -U laundry laundry_test
$env:TEST_DATABASE_URL = 'postgresql+psycopg://laundry:change-me@127.0.0.1:5432/laundry_test'
pytest -q -s
```

## 常見問題

- **`connection refused` / 無法連線資料庫**：確認 `docker compose ps` 顯示 PostgreSQL 已健康，並確認 `DATABASE_URL` 的連線埠、資料庫名稱及密碼。
- **手機看不到網頁**：確認手機和主機在同一網路、Uvicorn 使用 `--host 0.0.0.0`、防火牆放行 8000。
- **清除瀏覽器資料後不能取衣或取消排隊**：操作憑證僅在登記它的瀏覽器保存，關閉分頁或清除該分頁的 `sessionStorage` 後可能無法復原；請在課程展示前保留原瀏覽器資料。
- **頁面缺少樣式**：原始介面使用 Tailwind CDN，瀏覽器需要網路才能載入 Tailwind CSS。
- **Actions 失敗**：先查看該 run 的 PostgreSQL health check、套件安裝和 pytest 錯誤訊息。Actions 的測試資料庫是短暫服務，不會接觸你的正式資料庫。

## 限制與安全說明

- 本系統是課程展示版，沒有會員或管理員登入。床號是展示資料，不應放入敏感個資。
- 操作憑證可防止沒有憑證的訪客隨意取消/釋出，但無法證明床號持有人身分；同一瀏覽器使用者也能存取其憑證。
- 區域網路 HTTP 僅建議用於教室展示。正式公開部署前需設定 HTTPS、密鑰管理、備份、存取控制、速率限制與資料保留規則。
- PostgreSQL 不應直接暴露至公用網路；只開放應用程式連接資料庫。


## G1 / G2 專題與可重現展示資料

### 專題問題與解決方法

宿舍洗衣機使用者難以即時掌握設備是否運轉、何時完成與是否待取衣；只靠現場查看或口頭通知，也不容易讓不同裝置看到一致狀態。本專題以瀏覽器網頁提供洗衣機狀態公告、操作、倒數與排隊資訊，FastAPI 在伺服器端檢查操作，PostgreSQL 保存目前狀態與使用歷程，前端每 3 秒輪詢更新。系統是課程展示原型，沒有連接實體洗衣機感測器；床號是使用者自行輸入的識別文字，並非學籍驗證或會員登入。

### 組員與分工

| 組員 | 負責內容 |
| --- | --- |
| 李凡碩 | 上台報告 |
| 李易臻 | 前端介面呈現、測試與調整 |
| 王婉偊 | 後端架構、資料庫、系統整合 |
| 黃澤鈞 | 專題分析與規劃 |
| 張耀方 | 簡報製作 |

### 環境、安裝與重現方式

本專案使用 Python 套件清單 `requirements.txt`、FastAPI、SQLAlchemy 與 PostgreSQL；資料庫可用根目錄 `docker-compose.yml` 啟動。請依照上方「安裝與啟動」章節建立環境設定、啟動資料庫與 API，再由瀏覽器開啟前端。首次展示使用程式提供的示範洗衣機資料（washer1、washer2、dryer1）；不需下載外部資料集，也不應將真實個資放入公開展示。

重現操作：開啟首頁確認三台示範設備；輸入示範床號並開始洗衣；另一個瀏覽器或裝置重新載入／等待輪詢，確認同一設備狀態與結束時間一致；再依使用說明加入排隊、取消自己的排隊或確認取衣。若要重現自動化測試，安裝 `requirements.txt` 後在專案根目錄執行 `pytest -q`；GitHub Actions 也會在 push 與 pull request 時使用 PostgreSQL 16 執行測試。

### 範例輸出

`GET /api/machines` 會回傳機器狀態 JSON，欄位以實際 API 回應為準，例如：

```json
[
  {
    "machine_id": "washer1",
    "machine_type": "washer",
    "status": "idle",
    "current_bed": null,
    "end_time": null
  },
  {
    "machine_id": "dryer1",
    "machine_type": "dryer",
    "status": "running",
    "current_bed": "101-1",
    "end_time": "2026-11-30T15:40:00+08:00"
  }
]
```

以上為格式示例；時間與狀態會隨操作改變，實際結果請以啟動中的 API 為準。測試紀錄可在 GitHub 的 **Actions** 頁面檢視。

## 併發測試與資料庫保護

`tests/test_concurrency.py` 使用八個執行緒，以同步屏障一起送出同一台機器的開始請求，重複三輪。每個請求使用獨立的資料庫工作階段。測試預期每輪一筆 HTTP 201、七筆 HTTP 409，並檢查資料庫僅有一筆使用紀錄及一筆開始事件。實際結果請查看 pytest 或 Actions 日誌。

測試會清除測試資料表中的資料。請使用專用 PostgreSQL 資料庫，名稱須以 `_test` 結尾。未設定 `TEST_DATABASE_URL` 時測試會停止。上方測試指令中的 `createdb` 僅需在首次建立測試庫時執行。不要將正式資料庫改名後當作測試庫使用。GitHub Actions 會建立獨立的暫時測試庫。

## ER 圖與正規化

```mermaid
erDiagram
    machines ||--o{ queues : has
    machines ||--o{ usage_records : has
    machines ||--o{ operation_events : has
    machines {
        string machine_id PK
        string machine_name
        string status
    }
    queues {
        int queue_id PK
        string machine_id FK
        string bed_no
        datetime queue_time
    }
    usage_records {
        int usage_id PK
        string machine_id FK
        string bed_no
        datetime start_time
    }
    operation_events {
        int event_id PK
        string machine_id FK
        string event_type
        datetime created_at
    }
```

圖中僅列主要欄位，完整欄位請參考 `backend/models.py` 與 `database/schema.sql`。機器與排隊、使用紀錄、事件之間皆為一對多。每個欄位保存單一值，符合第一正規化的基本設計。各表以單欄主鍵識別紀錄，避免部分相依。機器名稱與類型集中於 machines，各紀錄透過 machine_id 參照機器，減少非鍵欄位間的重複與傳遞相依。床號是操作時輸入的識別文字，系統未建立學生身分資料表。

## 技術參考資料

- PostgreSQL Global Development Group. (n.d.). PostgreSQL 16 documentation: Explicit locking. https://www.postgresql.org/docs/16/explicit-locking.html
- PostgreSQL Global Development Group. (n.d.). PostgreSQL 16 documentation: Constraints. https://www.postgresql.org/docs/16/ddl-constraints.html
- SQLAlchemy. (n.d.). SELECT and related constructs. https://docs.sqlalchemy.org/en/20/core/selectable.html
- FastAPI. (n.d.). Testing. https://fastapi.tiangolo.com/tutorial/testing/

列鎖的行為與測試方法可參考上述文件。系統實際正確性仍須由本專案測試結果驗證。
