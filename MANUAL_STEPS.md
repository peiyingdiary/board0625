# 改為 PostgreSQL 後，您需要手動操作的步驟

程式已改為使用 PostgreSQL，以下步驟請依序在本機完成。

---

# 使用 pgAdmin（不用 Docker）完整步驟

以下為**不使用 Docker**、只用 **pgAdmin** 與本機 PostgreSQL 的詳細操作。

---

## 步驟 1：安裝 PostgreSQL（Windows）

1. 開啟瀏覽器，前往 [PostgreSQL 官網 Windows 下載頁](https://www.postgresql.org/download/windows/)。
2. 點選官方 **EDB** 的安裝程式連結，下載適合您系統的版本（例如 64 位元）。
3. 執行下載的安裝檔（如 `postgresql-16.x-windows-x64.exe`）。
4. 安裝精靈中：
   - **安裝目錄**：維持預設即可（例如 `C:\Program Files\PostgreSQL\16`）。
   - **選擇元件**：至少勾選 **PostgreSQL Server**、**pgAdmin 4**、**Command Line Tools**。
   - **資料目錄**：維持預設即可。
   - **設定 postgres 使用者密碼**：請輸入並**牢記**一組密碼（例如 `postgres` 或自訂），這是超級使用者 `postgres` 的密碼。
   - **Port**：維持 **5432**。
   - **Locale**：維持預設即可。
5. 完成安裝後，若勾選「Launch Stack Builder」可先取消，直接結束。
6. 確認服務已啟動：
   - 按 **Win + R**，輸入 `services.msc`  Enter。
   - 在清單中找到 **postgresql-x64-16**（或您的版本），狀態應為「正在執行」；若未執行，右鍵 →「啟動」。

---

## 步驟 2：開啟 pgAdmin 並連線到本機

1. 從開始選單或桌面捷徑開啟 **pgAdmin 4**。
2. 第一次開啟時可能會要求設定 **主密碼**（用來保護 pgAdmin 儲存的連線密碼），請設定並記住。
3. 左側「Browser」面板中，展開 **Servers**。
4. 若已有 **PostgreSQL 16**（或您的版本）：
   - 點選該伺服器，若要求輸入密碼，輸入安裝時設定的 **postgres 密碼**，可勾選「Save password」方便之後使用。
5. 若沒有現有伺服器：
   - 右鍵 **Servers** → **Register** → **Server**。
   - **General** 分頁：**Name** 填 `本機 PostgreSQL`（或任意名稱）。
   - **Connection** 分頁：
     - **Host name/address**：`localhost`
     - **Port**：`5432`
     - **Maintenance database**：`postgres`
     - **Username**：`postgres`
     - **Password**：安裝時設定的 postgres 密碼
   - 按 **Save**（可勾選 Save password）。連線成功後，左側會出現該伺服器。

---

## 步驟 3：建立資料庫 board_db

1. 在左側 **Servers** → 展開您的 **PostgreSQL 伺服器**（例如「本機 PostgreSQL」）。
2. 右鍵 **Databases** → **Create** → **Database**。
3. **Database** 分頁：
   - **Database**：輸入 `board_db`（不可改，程式預設用此名稱）。
   - **Owner**：選 `postgres`（先建立，之後再改擁有者也可）。
4. 按 **Save**。左側 **Databases** 下會出現 **board_db**。

---

## 步驟 4：建立使用者 board_user 並設定密碼

1. 在左側展開您的 **PostgreSQL 伺服器** → 展開 **Login/Group Roles**。
2. 右鍵 **Login/Group Roles** → **Create** → **Login/Group Role**。
3. **General** 分頁：
   - **Name**：`board_user`
4. **Definition** 分頁：
   - **Password**：輸入密碼（例如 `board_pass`），**請記住**，之後 DATABASE_URL 要用。
5. **Privileges** 分頁（可選，建議）：
   - 勾選 **Can login**。
6. 按 **Save**。

---

## 步驟 5：把 board_db 的權限給 board_user

1. 左側展開 **Databases** → 右鍵 **board_db** → **Query Tool**（開啟 SQL 查詢視窗）。
2. 在查詢視窗中**依序**貼上並執行以下 SQL（密碼請改成您在步驟 4 設的）：

```sql
-- 將資料庫擁有者改為 board_user（方便後續建表）
ALTER DATABASE board_db OWNER TO board_user;

-- 授予連線與使用權限
GRANT CONNECT ON DATABASE board_db TO board_user;
GRANT USAGE ON SCHEMA public TO board_user;
GRANT CREATE ON SCHEMA public TO board_user;
GRANT ALL PRIVILEGES ON ALL TABLES IN SCHEMA public TO board_user;
GRANT ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public TO board_user;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON TABLES TO board_user;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON SEQUENCES TO board_user;
```

3. 每段可一次全選後按 **F5** 或工具列 **Execute/Refresh** 執行；若有錯誤，檢查是否已先建立 `board_user` 與 `board_db`。

---

## 步驟 6：設定環境變數 DATABASE_URL

連線字串格式：

```
postgresql://使用者:密碼@主機:port/資料庫名
```

若您依上面步驟建立的使用者為 `board_user`、密碼為 `board_pass`，則為：

```
postgresql://board_user:board_pass@localhost:5432/board_db
```

**設定方式（擇一）：**

- **PowerShell 目前工作階段**（只在這一次開的終端有效）：
  ```powershell
  $env:DATABASE_URL = "postgresql://board_user:board_pass@localhost:5432/board_db"
  ```
- **Windows 系統環境變數**（永久）：
  1. **Win + R** → 輸入 `sysdm.cpl` → Enter。
  2. **進階** 分頁 → **環境變數**。
  3. 在使用者變數區按 **新增**：變數名稱 `DATABASE_URL`，變數值 `postgresql://board_user:board_pass@localhost:5432/board_db`（密碼請改成您在步驟 4 設的）。
  4. 確定後**重新開啟**命令提示字元或 PowerShell，再執行後續步驟。

若未設定環境變數，程式會使用 `app.py` 內的預設值  
`postgresql://board_user:board_pass@localhost:5432/board_db`，請確保與您在 pgAdmin 設的密碼一致，或直接改 `app.py` 裡該預設字串。

---

## 步驟 7：安裝 Python 套件

在專案根目錄（有 `requirements.txt` 的資料夾）開啟命令提示字元或 PowerShell，執行：

```bash
pip install -r requirements.txt
```

會安裝 Flask、flask-sqlalchemy、psycopg2-binary。

---

## 步驟 8：建立資料表（第一次執行）

在**同一個專案根目錄**執行：

```bash
python app.py
```

看到「留言板已啟動（PostgreSQL）」後，按 **Ctrl+C** 關閉。程式會自動建立資料表（users、posts、replies、likes）及管理員帳號 pei。

---

## 步驟 9：匯入舊資料（可選）

若要把現有 `data/users.json`、`data/posts.json` 匯入 PostgreSQL，在專案根目錄執行：

```bash
python migrate_json_to_pg.py
```

畫面會顯示已匯入的使用者、文章、回覆、按讚筆數。

---

## 步驟 10：啟動留言板

在專案根目錄執行：

```bash
python app.py
```

瀏覽器開啟 **http://127.0.0.1:8080/**。  
管理員帳號：**pei**，密碼：**123456**。

---

## 使用 pgAdmin 的檢查清單

- [ ] 已安裝 PostgreSQL（含 pgAdmin），服務正在執行
- [ ] pgAdmin 已連線到本機 PostgreSQL（postgres 密碼正確）
- [ ] 已建立資料庫 **board_db**
- [ ] 已建立角色 **board_user** 並設定密碼
- [ ] 已在 board_db 的 Query Tool 執行步驟 5 的 SQL
- [ ] 已設定 **DATABASE_URL**（或已改 app.py 預設連線字串）
- [ ] 已執行 **pip install -r requirements.txt**
- [ ] 已執行過一次 **python app.py** 以建立資料表
- [ ] （可選）已執行 **python migrate_json_to_pg.py**
- [ ] 能成功執行 **python app.py** 並開啟 http://127.0.0.1:8080/

---

# 其餘說明（Docker / 常見問題）

以下為原本的章節編號與 Docker 選項，供參考。

---

## 一、安裝 PostgreSQL（摘要）

1. 前往 [PostgreSQL 官網下載頁](https://www.postgresql.org/download/windows/)（Windows）。
2. 下載並執行安裝程式，依畫面指示完成安裝。
3. 安裝過程中請設定 **postgres 超級使用者密碼**，並記下來。
4. 安裝完成後，確認 PostgreSQL 服務已啟動（預設 port **5432**）。

若使用 **Docker**，可跳過上述安裝，改為在終端機執行：

```bash
docker run -d --name pg-board -e POSTGRES_PASSWORD=postgres -e POSTGRES_DB=board_db -p 5432:5432 postgres:15
```

（資料庫名：`board_db`，密碼：`postgres`，port：5432。）

---

## 二、建立資料庫與使用者（命令列 / 非 pgAdmin 時）

若不用 pgAdmin，可用 **psql** 或 pgAdmin 的 **Query Tool** 執行以下 SQL（密碼請改成您要的）：

```sql
CREATE DATABASE board_db;
CREATE USER board_user WITH PASSWORD 'board_pass';
ALTER DATABASE board_db OWNER TO board_user;
GRANT ALL PRIVILEGES ON DATABASE board_db TO board_user;
-- 接著連到 board_db 後執行：
GRANT USAGE ON SCHEMA public TO board_user;
GRANT CREATE ON SCHEMA public TO board_user;
GRANT ALL PRIVILEGES ON ALL TABLES IN SCHEMA public TO board_user;
GRANT ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public TO board_user;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON TABLES TO board_user;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON SEQUENCES TO board_user;
```

注意：`\c board_db` 是 psql 指令，在 pgAdmin Query Tool 中請先選取資料庫 **board_db** 再執行上述 GRANT。

---

## 三、設定環境變數 DATABASE_URL

連線字串格式：

```
postgresql://使用者:密碼@主機:port/資料庫名
```

- **本機 + 自建使用者**（依您實際密碼修改）：

  ```
  postgresql://board_user:board_pass@localhost:5432/board_db
  ```

- **Docker 預設**：

  ```
  postgresql://postgres:postgres@localhost:5432/board_db
  ```

設定方式二選一：

**方式 A：系統環境變數（建議）**

- Windows：  
  「本機」→ 右鍵「內容」→「進階系統設定」→「環境變數」→ 新增「使用者變數」：  
  名稱：`DATABASE_URL`  
  值：`postgresql://board_user:board_pass@localhost:5432/board_db`（改成您的連線字串）

- 或於 **PowerShell 目前工作階段** 執行（僅本次有效）：

  ```powershell
  $env:DATABASE_URL = "postgresql://board_user:board_pass@localhost:5432/board_db"
  ```

**方式 B：專案內 .env（需自行載入）**

- 在專案根目錄建立 `.env`，內容一行：

  ```
  DATABASE_URL=postgresql://board_user:board_pass@localhost:5432/board_db
  ```

- 若要用 `.env`，需在 `app.py` 開頭用 `python-dotenv` 載入，或改為從檔案讀取並設到 `os.environ["DATABASE_URL"]`。  
  目前程式預設為：未設定時使用  
  `postgresql://board_user:board_pass@localhost:5432/board_db`，  
  您也可直接改 `app.py` 裡該預設字串以符合您的環境。

---

## 四、安裝 Python 套件

在專案根目錄（含 `requirements.txt` 的目錄）執行：

```bash
pip install -r requirements.txt
```

會安裝：Flask、flask-sqlalchemy、psycopg2-binary。

---

## 五、建立資料表（第一次執行時）

在專案根目錄執行：

```bash
python -c "from app import app, db; from models import *; app.app_context().push(); db.create_all(); print('資料表已建立')"
```

或直接啟動一次應用程式（程式啟動時會自動執行 `db.create_all()`）：

```bash
python app.py
```

看到「留言板已啟動（PostgreSQL）」後按 **Ctrl+C** 關閉即可。此時資料表與管理員帳號（pei）已建立。

---

## 六、匯入現有 JSON 資料（僅第一次需要）

若要把目前 `data/users.json`、`data/posts.json` 的資料匯入 PostgreSQL，在專案根目錄執行：

```bash
python migrate_json_to_pg.py
```

畫面會顯示已匯入的使用者、文章、回覆、按讚數量。  
**注意**：重複執行會略過已存在的 id，不會重複插入；若要「重灌」，請先清空資料表或刪除資料庫再建立。

---

## 七、啟動留言板

在專案根目錄執行：

```bash
python app.py
```

或使用您原本的 `run.bat`（若內容是執行 `python app.py`）。

瀏覽器開啟：**http://127.0.0.1:8080/**

- 管理員帳號：**pei**，密碼：**123456**（與程式內 `ADMIN_USERNAME` / `ADMIN_PASSWORD` 一致）。

---

## 八、檢查清單（可自行勾選）

- [ ] PostgreSQL 已安裝且服務運行中（或 Docker 容器已啟動）
- [ ] 已建立資料庫 `board_db`（或您自訂的名稱）
- [ ] 已設定 `DATABASE_URL` 或已修改 `app.py` 內預設連線字串
- [ ] 已執行 `pip install -r requirements.txt`
- [ ] 已執行過一次 `python app.py` 或上述 `db.create_all()` 指令以建立資料表
- [ ] （可選）已執行 `python migrate_json_to_pg.py` 匯入舊資料
- [ ] 已能成功執行 `python app.py` 並在瀏覽器開啟 http://127.0.0.1:8080/

---

## 常見問題

- **連線被拒絕**：確認 PostgreSQL 服務已啟動，且 port 為 5432（或您設定的 port）。
- **密碼錯誤**：檢查 `DATABASE_URL` 中的密碼是否與資料庫使用者一致。
- **找不到模組 flask_sqlalchemy / psycopg2**：在正確的虛擬環境或 Python 環境下執行 `pip install -r requirements.txt`。
- **遷移腳本報錯「表已存在」**：正常，表示表已建立；若報主鍵重複，表示該筆資料已匯入過，腳本會略過。

完成以上步驟後，留言板即改為完全使用 PostgreSQL，不再讀寫 JSON 檔案。


用SQLite開啟資料庫db
https://inloop.github.io/sqlite-viewer/?utm_source=chatgpt.com