# -*- coding: utf-8 -*-
"""
留言板 Web 應用主模組（Flask + PostgreSQL）

架構角色：
  - 本模組為「表現層 + 路由層」：處理 HTTP 請求、表單、session、flash，
    並呼叫 database/models 進行持久化。
  - database.py：提供 Flask-SQLAlchemy 實例 (db)，供本模組與 models 共用。
  - models.py：定義 User / Post / Reply / Like ORM，需在 db.init_app 之後 import。

功能：註冊、登入、發文、回覆、按讚、管理員後台（刪除/編輯/停權/排序）。
"""
# ----- 標準庫 -----
import os          # 路徑、環境變數
import re          # 帳號格式驗證
import hashlib     # 密碼雜湊
import logging     # 結構化日誌，方便除錯
import time        # 時間戳（cache_bust）
import uuid        # 產生唯一 ID
from datetime import datetime, timedelta  # 建立時間、區間
from functools import wraps   # 裝飾器保留原函式資訊

# ----- Flask -----
from flask import Flask, request, redirect, url_for, render_template, session, flash, Response

# ----- 資料庫 -----
from database import db

# ----- 建立 Flask 應用 -----
app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "dev-secret-key-change-me")

# 資料庫連線（正式環境請用環境變數 DATABASE_URL）
app.config["SQLALCHEMY_DATABASE_URI"] = os.environ.get(
    "DATABASE_URL",
    "sqlite:///board_dev.db"
    #"sqlite:///board_interview.db"

)
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
db.init_app(app)

# ----- 日誌（方便未來 debug，可依環境調整 level） -----
logger = logging.getLogger(__name__)
_handler = logging.StreamHandler()
_handler.setFormatter(logging.Formatter(
    "[%(asctime)s] %(levelname)s in %(module)s: %(message)s"
))
logger.addHandler(_handler)
logger.setLevel(logging.DEBUG if os.environ.get("FLASK_DEBUG") else logging.INFO)

# ----- 資料目錄（遷移腳本讀取 JSON 用） -----
DATA_DIR = os.path.join(os.path.dirname(__file__), "data")
USERS_FILE = os.path.join(DATA_DIR, "users.json")
POSTS_FILE = os.path.join(DATA_DIR, "posts.json")

# ----- 管理員帳號（若不存在會自動建立；密碼以程式為準會同步更新） -----
ADMIN_USERNAME = "pei"
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "123456")
ADMIN_USER_ID = "admin-pei-001"

# ----- 回覆心情：文字對應圖示（模板中只顯示圖示不顯示文字） -----
MOOD_EMOJI = {"開心": "😊", "難過": "😢", "生氣": "😠", "讚": "👍", "驚訝": "😲"}

# ----- 驗證常數（與 models 欄位長度一致，便於防呆與錯誤訊息） -----
USERNAME_MIN_LEN = 5
USERNAME_MAX_LEN = 80   # 對應 User.username
NICKNAME_MAX_LEN = 80   # 對應 User.nickname
PASSWORD_MIN_LEN = 6
USERNAME_ALLOWED_PATTERN = re.compile(r"^[a-zA-Z0-9_\u4e00-\u9fff]+$")  # 英文、數字、底線、中文
TITLE_MAX_LEN = 200     # 對應 Post.title
CONTENT_MAX_LEN = 50000 # 文章/回覆內容合理上限
MOOD_MAX_LEN = 20       # 對應 Reply.mood


# ----- 載入模型（需在 db.init_app 之後） -----
import models  # noqa: F401, E402  # 註冊 User, Post, Reply, Like


# ==================== 資料與權限輔助函式 ====================
# 密碼雜湊、時間/ORM 轉 dict、管理員確保、登入/管理員裝飾器

def hash_password(password):
    """將密碼以 SHA256 雜湊後回傳，儲存時不存明碼。"""
    return hashlib.sha256(password.encode("utf-8")).hexdigest()


def _validate_username(s):
    """驗證帳號：長度與允許字元。回傳 (ok: bool, message: str)。"""
    if not s or len(s) < USERNAME_MIN_LEN:
        return False, f"帳號至少 {USERNAME_MIN_LEN} 個字元。"
    if len(s) > USERNAME_MAX_LEN:
        return False, f"帳號不可超過 {USERNAME_MAX_LEN} 個字元。"
    if not USERNAME_ALLOWED_PATTERN.match(s):
        return False, "帳號僅限英文、數字、底線與中文。"
    return True, ""


def _validate_password(pw, pw2=None):
    """驗證密碼長度；若提供 pw2 則檢查兩次輸入一致。回傳 (ok: bool, message: str)。"""
    if not pw or len(pw) < PASSWORD_MIN_LEN:
        return False, f"密碼至少 {PASSWORD_MIN_LEN} 個字元。"
    if pw2 is not None and pw != pw2:
        return False, "兩次密碼不一致。"
    return True, ""


def _validate_mood(mood):
    """驗證心情欄位：空白或須在 MOOD_EMOJI 內，且長度不超過 MOOD_MAX_LEN。"""
    if not mood or not mood.strip():
        return True
    mood = mood.strip()
    if len(mood) > MOOD_MAX_LEN:
        return False
    return mood in MOOD_EMOJI


def _dt_str(dt):
    """datetime 轉成模板可用的字串（ISO 前 16 字元，T 改空格）。"""
    if dt is None:
        return ""
    s = dt.isoformat() if hasattr(dt, "isoformat") else str(dt)
    return s[:16].replace("T", " ") if len(s) >= 16 else s


def _reply_to_dict(reply):
    """Reply ORM 轉成模板用的 dict（含 author_name）。"""
    author_name = reply.author.username if reply.author else ""
    created = reply.created_at
    return {
        "id": reply.id,
        "content": reply.content or "",
        "mood": reply.mood or "",
        "author_id": reply.author_id,
        "author_name": author_name,
        "created_at": created.isoformat() if hasattr(created, "isoformat") else str(created),
    }


def _post_to_dict(post):
    """Post ORM 轉成模板用的 dict（含 author_name、replies、likes）。"""
    author_name = post.author.username if post.author else ""
    created = post.created_at
    replies = sorted(post.replies.all(), key=lambda r: r.created_at) if hasattr(post.replies, "all") else list(post.replies)
    like_user_ids = [l.user_id for l in (post.likes.all() if hasattr(post.likes, "all") else post.likes)]
    return {
        "id": post.id,
        "title": post.title,
        "content": post.content or "",
        "author_id": post.author_id,
        "author_name": author_name,
        "created_at": created.isoformat() if hasattr(created, "isoformat") else str(created),
        "replies": [_reply_to_dict(r) for r in replies],
        "likes": like_user_ids,
    }


def ensure_admin_user():
    """若管理員帳號不存在則建立；已存在則同步密碼與 is_admin（啟動時呼叫）。"""
    from models import User
    user = User.query.filter(
        (User.username == ADMIN_USERNAME) | (User.id == ADMIN_USER_ID)
    ).first()
    pw = hash_password(ADMIN_PASSWORD)
    if user:
        user.password_hash = pw
        user.is_admin = True
        user.suspended = False
        db.session.commit()
        logger.info("Admin user '%s' (id=%s) password/settings synced.", ADMIN_USERNAME, ADMIN_USER_ID)
        return
    user = User(
        id=ADMIN_USER_ID,
        username=ADMIN_USERNAME,
        password_hash=pw,
        created_at=datetime.now(),
        is_admin=True,
        suspended=False,
    )
    db.session.add(user)
    db.session.commit()
    logger.info("Admin user '%s' (id=%s) created.", ADMIN_USERNAME, ADMIN_USER_ID)


def login_required(f):
    """裝飾器：未登入則導向登入頁，已登入才執行被裝飾的函式（如發文、按讚）。"""
    @wraps(f)
    def wrapped(*args, **kwargs):
        if not session.get("user_id"):
            flash("請先登入。", "warning")
            return redirect(url_for("login"))
        return f(*args, **kwargs)
    return wrapped


def admin_required(f):
    """裝飾器：未登入導向登入頁；非管理員則顯示錯誤並返回，僅管理員可執行（如刪除文章/回覆）。"""
    @wraps(f)
    def wrapped(*args, **kwargs):
        if not session.get("user_id"):
            flash("請先登入。", "warning")
            return redirect(url_for("login"))
        if not session.get("is_admin"):
            flash("僅管理員可執行此操作。", "error")
            return redirect(request.referrer or url_for("index"))
        return f(*args, **kwargs)
    return wrapped


@app.context_processor
def inject_template_vars():
    """注入全域變數到所有模板：is_admin、current_user_id、cache_bust（開發時防 CSS 快取）、mood_emoji。"""
    is_admin = bool(session.get("is_admin")) or session.get("username") == ADMIN_USERNAME
    cache_bust = int(time.time()) if app.debug else None
    return {"is_admin": is_admin, "current_user_id": session.get("user_id"), "cache_bust": cache_bust, "mood_emoji": MOOD_EMOJI, "ADMIN_USER_ID": ADMIN_USER_ID, "ADMIN_USERNAME": ADMIN_USERNAME}


# ==================== 路由（公開與需登入） ====================
# 以下依功能分組：首頁 → 註冊/登入/登出 → 文章 CRUD → 回覆/按讚 → 管理員後台

PER_PAGE = 10  # 首頁每頁文章數
SEARCH_Q_MAX_LEN = 200


def _parse_search_q():
    """從 query 取得搜尋關鍵字（長度上限）。"""
    return (request.args.get("q") or "").strip()[:SEARCH_Q_MAX_LEN]


def _parse_search_in(default, allowed):
    """從 query 取得搜尋欄位，不在允許清單內則用預設值。"""
    val = request.args.get("search_in", default)
    return val if val in allowed else default


def _admin_list_redirect(endpoint, default_search_in):
    """管理員列表操作後導回，保留搜尋參數（POST hidden 或 GET）。"""
    q = (request.form.get("q") or request.args.get("q") or "").strip()[:SEARCH_Q_MAX_LEN]
    search_in = request.form.get("search_in") or request.args.get("search_in") or default_search_in
    if q:
        return redirect(url_for(endpoint, q=q, search_in=search_in))
    return redirect(url_for(endpoint))


@app.route("/")
def index():
    """首頁：支援依標題/內容/作者搜尋，分頁每頁 10 篇。"""
    from models import Post, User
    from sqlalchemy import or_

    page = request.args.get("page", 1, type=int)
    if page < 1:
        page = 1
    q = _parse_search_q()
    search_in = _parse_search_in("title", ("title", "content", "author"))

    query = Post.query.order_by(Post.sort_order.asc(), Post.created_at.desc())

    if q:
        if search_in == "title":
            query = query.filter(Post.title.ilike(f"%{q}%"))
        elif search_in == "content":
            query = query.filter(Post.content.ilike(f"%{q}%"))
        elif search_in == "author":
            query = query.join(User, Post.author_id == User.id).filter(
                or_(User.username.ilike(f"%{q}%"), User.nickname.ilike(f"%{q}%"))
            )

    pagination = query.paginate(page=page, per_page=PER_PAGE, error_out=False)
    posts_orm = pagination.items
    posts = [_post_to_dict(p) for p in posts_orm]
    return render_template(
        "index.html",
        posts=posts,
        pagination=pagination,
        search_q=q,
        search_in=search_in,
    )


@app.route("/register", methods=["GET", "POST"])
def register():
    """註冊：GET 顯示表單，POST 驗證帳號/密碼/暱稱後寫入 DB 並導向登入頁。"""
    from models import User
    if request.method == "POST":
        username = (request.form.get("username") or "").strip()
        nickname = (request.form.get("nickname") or "").strip()
        password = request.form.get("password") or ""
        password2 = request.form.get("password2") or ""

        ok, msg = _validate_username(username)
        if not ok:
            logger.debug("Register validation failed: username '%s' -> %s", username[:20], msg)
            flash(msg, "error")
            return render_template("register.html")
        ok, msg = _validate_password(password, password2)
        if not ok:
            logger.debug("Register validation failed: password -> %s", msg)
            flash(msg, "error")
            return render_template("register.html")
        if nickname and len(nickname) > NICKNAME_MAX_LEN:
            flash(f"暱稱不可超過 {NICKNAME_MAX_LEN} 個字元。", "error")
            return render_template("register.html")

        if User.query.filter_by(username=username).first():
            logger.info("Register rejected: username already exists '%s'", username)
            flash("此帳號已被使用。", "error")
            return render_template("register.html")

        user_id = str(uuid.uuid4())
        user = User(
            id=user_id,
            username=username,
            nickname=(nickname or username)[:NICKNAME_MAX_LEN],
            password_hash=hash_password(password),
            created_at=datetime.now(),
            suspended=False,
        )
        db.session.add(user)
        db.session.commit()
        logger.info("User registered: id=%s username=%s", user_id, username)
        flash("註冊成功，請登入。", "success")
        return redirect(url_for("login"))

    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    """登入：GET 顯示表單，POST 驗證帳密後寫入 session 並導向首頁。"""
    from models import User
    if request.method == "POST":
        username = (request.form.get("username") or "").strip()[:USERNAME_MAX_LEN]
        password = (request.form.get("password") or "")[:500]  # 防呆：避免過長密碼

        if not username or not password:
            flash("請輸入帳號與密碼。", "error")
            return render_template("login.html")

        user = User.query.filter_by(username=username).first()
        pw_hash = hash_password(password)
        if not user or user.password_hash != pw_hash:
            logger.info("Login failed: username='%s' (user not found or wrong password)", username)
            flash("帳號或密碼錯誤。", "error")
            return render_template("login.html")

        if user.suspended:
            logger.warning("Login rejected: suspended user '%s'", username)
            flash("此帳號已停權。", "error")
            return render_template("login.html")

        session["user_id"] = user.id
        session["username"] = user.username
        session["nickname"] = (user.nickname or user.username or "").strip() or user.username
        session["is_admin"] = bool(
            user.is_admin or user.username == ADMIN_USERNAME or user.id == ADMIN_USER_ID
        )
        logger.info("User logged in: id=%s username=%s", user.id, user.username)
        flash("登入成功。", "success")
        return redirect(url_for("index"))

    return render_template("login.html")


@app.route("/logout")
def logout():
    """登出：清除 session 後導向首頁。"""
    uid = session.get("user_id")
    session.clear()
    if uid:
        logger.info("User logged out: id=%s", uid)
    flash("已登出。", "success")
    return redirect(url_for("index"))


@app.route("/post/new", methods=["GET", "POST"])
@login_required
def new_post():
    """發表新文章：需登入。POST 時驗證標題/內容長度後寫入 DB 並導向該篇文章頁。"""
    from models import Post
    if request.method == "POST":
        title = (request.form.get("title") or "").strip()[:TITLE_MAX_LEN]
        content_raw = (request.form.get("content") or "").strip()

        if not title:
            flash("請輸入標題。", "error")
            return render_template("new_post.html")
        if len(content_raw) > CONTENT_MAX_LEN:
            flash(f"內容不可超過 {CONTENT_MAX_LEN} 個字元。", "error")
            return render_template("new_post.html")
        content = content_raw

        post_id = str(uuid.uuid4())
        post = Post(
            id=post_id,
            title=title,
            content=content,
            author_id=session["user_id"],
            created_at=datetime.now(),
        )
        db.session.add(post)
        db.session.commit()
        logger.info("Post created: id=%s title=%s author_id=%s", post_id, title[:30], session["user_id"])
        flash("發文成功。", "success")
        return redirect(url_for("view_post", post_id=post_id))

    return render_template("new_post.html")


@app.route("/post/<post_id>", methods=["GET", "POST"])
def view_post(post_id):
    """單篇文章頁：GET 顯示文章與回覆；POST 為送出回覆（需登入，可帶心情）。"""
    from models import Post, Reply
    post_orm = Post.query.get(post_id)
    if not post_orm:
        logger.debug("view_post: post not found id=%s", post_id)
        flash("找不到該文章。", "error")
        return redirect(url_for("index"))

    if request.method == "POST":
        if not session.get("user_id"):
            flash("請先登入才能回覆。", "warning")
            return redirect(url_for("login"))

        content = (request.form.get("content") or "").strip()[:CONTENT_MAX_LEN]
        if not content:
            flash("請輸入回覆內容。", "error")
            return render_template("post.html", post=_post_to_dict(post_orm))
        content_raw_len = len((request.form.get("content") or "").strip())
        if content_raw_len > CONTENT_MAX_LEN:
            flash(f"回覆內容不可超過 {CONTENT_MAX_LEN} 個字元。", "error")
            return render_template("post.html", post=_post_to_dict(post_orm))

        mood = (request.form.get("mood") or "").strip()[:MOOD_MAX_LEN]
        if mood and not _validate_mood(mood):
            flash("請選擇有效的心情。", "error")
            return render_template("post.html", post=_post_to_dict(post_orm))

        reply_id = str(uuid.uuid4())
        reply = Reply(
            id=reply_id,
            post_id=post_id,
            content=content,
            mood=mood if mood in MOOD_EMOJI else None,
            author_id=session["user_id"],
            created_at=datetime.now(),
        )
        db.session.add(reply)
        db.session.commit()
        logger.info("Reply created: id=%s post_id=%s author_id=%s", reply_id, post_id, session["user_id"])
        flash("回覆成功。", "success")
        return redirect(url_for("view_post", post_id=post_id))

    return render_template("post.html", post=_post_to_dict(post_orm))


@app.route("/post/<post_id>/like", methods=["POST"])
@login_required
def toggle_like(post_id):
    """按讚／收回讚：將當前使用者加入或移出該文章的 likes 表。"""
    from models import Post, Like
    post = Post.query.get(post_id)
    if not post:
        logger.debug("toggle_like: post not found id=%s", post_id)
        flash("找不到該文章。", "error")
        return redirect(url_for("index"))
    user_id = session["user_id"]
    like = Like.query.filter_by(post_id=post_id, user_id=user_id).first()
    if like:
        db.session.delete(like)
        logger.info("Like removed: post_id=%s user_id=%s", post_id, user_id)
        flash("已收回讚。", "success")
    else:
        db.session.add(Like(post_id=post_id, user_id=user_id))
        logger.info("Like added: post_id=%s user_id=%s", post_id, user_id)
        flash("已按讚。", "success")
    db.session.commit()
    return redirect(request.referrer or url_for("view_post", post_id=post_id))


@app.route("/post/<post_id>/delete", methods=["POST"])
@login_required
def delete_post(post_id):
    """刪除整篇文章（含其所有回覆與按讚）：僅管理員或文章作者可刪除。"""
    from models import Post
    post = Post.query.get(post_id)
    if not post:
        logger.debug("delete_post: post not found id=%s", post_id)
        flash("找不到該文章。", "error")
        return redirect(url_for("index"))
    if not session.get("is_admin") and post.author_id != session.get("user_id"):
        logger.warning("delete_post denied: user_id=%s not author/admin for post_id=%s", session.get("user_id"), post_id)
        flash("僅能刪除自己的文章或由管理員刪除。", "error")
        return redirect(request.referrer or url_for("index"))
    db.session.delete(post)  # cascade 會刪除 replies 與 likes
    db.session.commit()
    logger.info("Post deleted: id=%s by user_id=%s", post_id, session["user_id"])
    flash("文章已刪除。", "success")
    return redirect(url_for("index"))


@app.route("/post/<post_id>/edit", methods=["GET", "POST"])
@login_required
def edit_post(post_id):
    """編輯文章：僅管理員或文章作者可編輯標題與內容。"""
    from models import Post
    post = Post.query.get(post_id)
    if not post:
        logger.debug("edit_post: post not found id=%s", post_id)
        flash("找不到該文章。", "error")
        return redirect(url_for("index"))
    if not session.get("is_admin") and post.author_id != session.get("user_id"):
        logger.warning("edit_post denied: user_id=%s not author/admin for post_id=%s", session.get("user_id"), post_id)
        flash("僅能編輯自己的文章或由管理員編輯。", "error")
        return redirect(url_for("view_post", post_id=post_id))

    if request.method == "POST":
        title = (request.form.get("title") or "").strip()[:TITLE_MAX_LEN]
        content_raw = (request.form.get("content") or "").strip()
        if not title:
            flash("請輸入標題。", "error")
            return render_template("edit_post.html", post=_post_to_dict(post))
        if len(content_raw) > CONTENT_MAX_LEN:
            flash(f"內容不可超過 {CONTENT_MAX_LEN} 個字元。", "error")
            return render_template("edit_post.html", post=_post_to_dict(post))
        post.title = title
        post.content = content_raw
        db.session.commit()
        logger.info("Post updated: id=%s by user_id=%s", post_id, session["user_id"])
        flash("文章已更新。", "success")
        return redirect(url_for("view_post", post_id=post_id))

    return render_template("edit_post.html", post=_post_to_dict(post))


@app.route("/post/<post_id>/reply/<reply_id>/delete", methods=["POST"])
@login_required
def delete_reply(post_id, reply_id):
    """刪除該文章下的單則回覆：僅管理員或該則回覆作者可刪除。"""
    from models import Reply
    reply = Reply.query.filter_by(id=reply_id, post_id=post_id).first()
    if not reply:
        logger.debug("delete_reply: reply not found post_id=%s reply_id=%s", post_id, reply_id)
        flash("找不到該回覆。", "error")
        return redirect(url_for("view_post", post_id=post_id))
    if not session.get("is_admin") and reply.author_id != session.get("user_id"):
        logger.warning("delete_reply denied: user_id=%s for reply_id=%s", session.get("user_id"), reply_id)
        flash("僅能刪除自己的回覆或由管理員刪除。", "error")
        return redirect(url_for("view_post", post_id=post_id))
    db.session.delete(reply)
    db.session.commit()
    logger.info("Reply deleted: id=%s post_id=%s by user_id=%s", reply_id, post_id, session["user_id"])
    flash("回覆已刪除。", "success")
    return redirect(url_for("view_post", post_id=post_id))


@app.route("/post/<post_id>/reply/<reply_id>/edit", methods=["GET", "POST"])
@login_required
def edit_reply(post_id, reply_id):
    """編輯回覆：僅管理員或該則回覆作者可編輯內容與心情。"""
    from models import Post, Reply
    post_orm = Post.query.get(post_id)
    if not post_orm:
        logger.debug("edit_reply: post not found id=%s", post_id)
        flash("找不到該文章。", "error")
        return redirect(url_for("index"))
    reply = Reply.query.filter_by(id=reply_id, post_id=post_id).first()
    if not reply:
        logger.debug("edit_reply: reply not found post_id=%s reply_id=%s", post_id, reply_id)
        flash("找不到該回覆。", "error")
        return redirect(url_for("view_post", post_id=post_id))
    if not session.get("is_admin") and reply.author_id != session.get("user_id"):
        logger.warning("edit_reply denied: user_id=%s for reply_id=%s", session.get("user_id"), reply_id)
        flash("僅能編輯自己的回覆或由管理員編輯。", "error")
        return redirect(url_for("view_post", post_id=post_id))

    if request.method == "POST":
        content_raw = (request.form.get("content") or "").strip()
        mood = (request.form.get("mood") or "").strip()[:MOOD_MAX_LEN]
        if not content_raw:
            flash("請輸入回覆內容。", "error")
            return render_template("edit_reply.html", post=_post_to_dict(post_orm), reply=_reply_to_dict(reply))
        if len(content_raw) > CONTENT_MAX_LEN:
            flash(f"回覆內容不可超過 {CONTENT_MAX_LEN} 個字元。", "error")
            return render_template("edit_reply.html", post=_post_to_dict(post_orm), reply=_reply_to_dict(reply))
        if mood and not _validate_mood(mood):
            flash("請選擇有效的心情。", "error")
            return render_template("edit_reply.html", post=_post_to_dict(post_orm), reply=_reply_to_dict(reply))
        reply.content = content_raw
        reply.mood = mood if mood in MOOD_EMOJI else None
        db.session.commit()
        logger.info("Reply updated: id=%s post_id=%s by user_id=%s", reply_id, post_id, session["user_id"])
        flash("回覆已更新。", "success")
        return redirect(url_for("view_post", post_id=post_id))

    return render_template("edit_reply.html", post=_post_to_dict(post_orm), reply=_reply_to_dict(reply))


# ==================== 管理員後台 ====================
# 儀表板、使用者列表/停權、文章列表/排序、回覆列表；皆需 admin_required

@app.route("/admin")
@admin_required
def admin_index():
    """後台儀表板：顯示新增發文數、留言數、註冊人數與近期成長幅度。"""
    from models import User, Post, Reply
    now = datetime.now()
    recent_end = now
    recent_start = now - timedelta(days=7)
    prev_start = now - timedelta(days=14)

    total_posts = Post.query.count()
    total_replies = Reply.query.count()
    total_users = User.query.count()

    new_posts_7 = Post.query.filter(Post.created_at >= recent_start, Post.created_at <= recent_end).count()
    new_users_7 = User.query.filter(User.created_at >= recent_start, User.created_at <= recent_end).count()
    new_replies_7 = Reply.query.filter(Reply.created_at >= recent_start, Reply.created_at <= recent_end).count()

    posts_prev_7 = Post.query.filter(Post.created_at >= prev_start, Post.created_at < recent_start).count()
    replies_prev_7 = Reply.query.filter(Reply.created_at >= prev_start, Reply.created_at < recent_start).count()
    users_prev_7 = User.query.filter(User.created_at >= prev_start, User.created_at < recent_start).count()

    def growth(current, previous):
        if previous == 0:
            return (current * 100) if current else 0
        return round((current - previous) / previous * 100, 1)

    stats = {
        "total_posts": total_posts,
        "total_replies": total_replies,
        "total_users": total_users,
        "new_posts_7": new_posts_7,
        "new_replies_7": new_replies_7,
        "new_users_7": new_users_7,
        "growth_posts": growth(new_posts_7, posts_prev_7),
        "growth_replies": growth(new_replies_7, replies_prev_7),
        "growth_users": growth(new_users_7, users_prev_7),
    }
    return render_template("admin/dashboard.html", stats=stats)


@app.route("/admin/users")
@admin_required
def admin_users():
    """使用者列表：支援依使用者名稱／暱稱搜尋。"""
    from models import User
    from sqlalchemy import or_

    q = _parse_search_q()
    search_in = _parse_search_in("username", ("username", "nickname"))
    query = User.query.order_by(User.created_at.desc())
    if q:
        if search_in == "username":
            query = query.filter(User.username.ilike(f"%{q}%"))
        else:
            query = query.filter(
                or_(User.nickname.ilike(f"%{q}%"), User.username.ilike(f"%{q}%"))
            )
    users_orm = query.all()
    users = [
        {
            "id": u.id,
            "username": u.username,
            "created_at": u.created_at.isoformat() if hasattr(u.created_at, "isoformat") else str(u.created_at),
            "is_admin": u.is_admin,
            "suspended": u.suspended,
        }
        for u in users_orm
    ]
    return render_template("admin/users.html", users=users, search_q=q, search_in=search_in)


@app.route("/admin/users/<user_id>/toggle-suspend", methods=["POST"])
@admin_required
def admin_toggle_suspend(user_id):
    """切換使用者停權狀態；管理員帳號不可停權。"""
    from models import User
    if user_id == ADMIN_USER_ID:
        logger.warning("admin_toggle_suspend: attempt on ADMIN_USER_ID blocked")
        flash("無法停權管理員帳號。", "error")
        return _admin_list_redirect("admin_users", "username")
    user = User.query.get(user_id)
    if not user:
        logger.debug("admin_toggle_suspend: user not found id=%s", user_id)
        flash("找不到該使用者。", "error")
        return _admin_list_redirect("admin_users", "username")
    if user.username == ADMIN_USERNAME:
        logger.warning("admin_toggle_suspend: attempt on ADMIN_USERNAME blocked")
        flash("無法停權管理員帳號。", "error")
        return _admin_list_redirect("admin_users", "username")
    user.suspended = not user.suspended
    db.session.commit()
    logger.info("User suspend toggled: id=%s suspended=%s by admin=%s", user_id, user.suspended, session.get("user_id"))
    flash("已更新使用者狀態。", "success")
    return _admin_list_redirect("admin_users", "username")


@app.route("/admin/posts")
@admin_required
def admin_posts():
    """全部文章列表：支援依標題／內容／作者搜尋，依管理員設定順序再依時間排序。"""
    from models import Post, User
    from sqlalchemy import or_

    q = _parse_search_q()
    search_in = _parse_search_in("title", ("title", "content", "author"))
    query = Post.query.order_by(Post.sort_order.asc(), Post.created_at.desc())
    if q:
        if search_in == "title":
            query = query.filter(Post.title.ilike(f"%{q}%"))
        elif search_in == "content":
            query = query.filter(Post.content.ilike(f"%{q}%"))
        elif search_in == "author":
            query = query.join(User, Post.author_id == User.id).filter(
                or_(User.username.ilike(f"%{q}%"), User.nickname.ilike(f"%{q}%"))
            )
    posts_orm = query.all()
    posts = [_post_to_dict(p) for p in posts_orm]
    return render_template("admin/posts.html", posts=posts, search_q=q, search_in=search_in)


@app.route("/admin/posts/reorder")
@admin_required
def admin_posts_reorder():
    """管理員調整文章顯示順序：先正規化 sort_order，再顯示可上移/下移的列表。"""
    from models import Post
    # 正規化：依目前順序賦予 0, 1, 2, ... 避免重複造成排序混亂
    posts_orm = Post.query.order_by(Post.sort_order.asc(), Post.created_at.desc()).all()
    for i, p in enumerate(posts_orm):
        if p.sort_order != i:
            p.sort_order = i
    db.session.commit()
    posts = [_post_to_dict(p) for p in posts_orm]
    return render_template("admin/posts_reorder.html", posts=posts)


@app.route("/admin/posts/<post_id>/move-up", methods=["POST"])
@admin_required
def admin_post_move_up(post_id):
    """將文章上移（與前一篇交換順序）。"""
    from models import Post
    post = Post.query.get(post_id)
    if not post:
        flash("找不到該文章。", "error")
        return redirect(url_for("admin_posts_reorder"))
    # 目前順序下，排在前一篇的貼文
    prev = Post.query.filter(
        (Post.sort_order < post.sort_order) | ((Post.sort_order == post.sort_order) & (Post.created_at > post.created_at))
    ).order_by(Post.sort_order.desc(), Post.created_at.asc()).first()
    if not prev:
        flash("已在最上方。", "info")
        return redirect(url_for("admin_posts_reorder"))
    post.sort_order, prev.sort_order = prev.sort_order, post.sort_order
    db.session.commit()
    flash("已上移。", "success")
    return redirect(url_for("admin_posts_reorder"))


@app.route("/admin/posts/<post_id>/move-down", methods=["POST"])
@admin_required
def admin_post_move_down(post_id):
    """將文章下移（與後一篇交換順序）。"""
    from models import Post
    post = Post.query.get(post_id)
    if not post:
        flash("找不到該文章。", "error")
        return redirect(url_for("admin_posts_reorder"))
    # 目前順序下，排在後一篇的貼文
    nxt = Post.query.filter(
        (Post.sort_order > post.sort_order) | ((Post.sort_order == post.sort_order) & (Post.created_at < post.created_at))
    ).order_by(Post.sort_order.asc(), Post.created_at.desc()).first()
    if not nxt:
        flash("已在最下方。", "info")
        return redirect(url_for("admin_posts_reorder"))
    post.sort_order, nxt.sort_order = nxt.sort_order, post.sort_order
    db.session.commit()
    flash("已下移。", "success")
    return redirect(url_for("admin_posts_reorder"))


@app.route("/admin/replies")
@admin_required
def admin_replies():
    """全部留言列表：支援依留言內容／作者／所屬文章標題搜尋。"""
    from models import Reply, Post, User
    from sqlalchemy import or_

    q = _parse_search_q()
    search_in = _parse_search_in("content", ("content", "author", "post_title"))
    query = (
        Reply.query.join(Post, Reply.post_id == Post.id)
        .join(User, Reply.author_id == User.id)
        .order_by(Reply.created_at.desc())
    )
    if q:
        if search_in == "content":
            query = query.filter(Reply.content.ilike(f"%{q}%"))
        elif search_in == "author":
            query = query.filter(
                or_(User.username.ilike(f"%{q}%"), User.nickname.ilike(f"%{q}%"))
            )
        elif search_in == "post_title":
            query = query.filter(Post.title.ilike(f"%{q}%"))
    replies_orm = query.all()
    replies_flat = []
    for r in replies_orm:
        replies_flat.append({
            "reply": _reply_to_dict(r),
            "post_title": r.post.title if r.post else "",
            "post_id": r.post_id,
        })
    return render_template("admin/replies.html", replies_flat=replies_flat, search_q=q, search_in=search_in)


# ==================== 錯誤處理（記錄未捕捉例外，方便 debug） ====================

@app.errorhandler(500)
def internal_error(exc):
    """記錄 500 錯誤後回傳簡短訊息（方便從 log 追蹤）。"""
    logger.exception("Unhandled exception (500): %s", exc)
    return Response("伺服器發生錯誤，請稍後再試。", status=500, mimetype="text/plain; charset=utf-8")


# ==================== 程式進入點 ====================
# 直接執行 python app.py 時：建立表、確保管理員帳號、啟動開發伺服器

if __name__ == "__main__":
    with app.app_context():
        db.create_all()   # 若表不存在則建立
        try:
            from sqlalchemy import text
            db.session.execute(text("ALTER TABLE posts ADD COLUMN IF NOT EXISTS sort_order INTEGER NOT NULL DEFAULT 0"))
            db.session.commit()
            logger.debug("DB schema check: sort_order column ensured")
        except Exception as e:
            db.session.rollback()
            logger.debug("DB schema check: %s", e)
        ensure_admin_user()

    PORT = int(os.environ.get("PORT", 8080))
    logger.info("Starting message board app on port %s (PostgreSQL)", PORT)
    print("=" * 50)
    print("留言板已啟動（PostgreSQL）")
    print("請在瀏覽器開啟: http://127.0.0.1:{}/".format(PORT))
    print("按 Ctrl+C 可停止伺服器")
    print("=" * 50)

    app.config["TEMPLATES_AUTO_RELOAD"] = True
    app.run(host="0.0.0.0", port=8080, debug=True, use_reloader=True, threaded=True)
    

