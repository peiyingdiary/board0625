# -*- coding: utf-8 -*-
"""
ORM 模型：User、Post、Reply、Like（供 app 使用，需在 app 建立 db 後 import）
這份程式碼是使用 SQLAlchemy ORM 建立資料模型，定義留言板系統中的 User、Post、Reply 與 Like 四個資料表，以及它們之間的關聯關係。透過 ORM，我可以直接使用 Python 類別進行資料的新增、查詢、修改與刪除，而不需要頻繁撰寫 SQL，提升開發效率與程式可維護性。
"""
from database import db
from datetime import datetime


class User(db.Model):
    __tablename__ = "users"
    id = db.Column(db.String(64), primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    nickname = db.Column(db.String(80), nullable=True)
    password_hash = db.Column(db.String(64), nullable=False)
    # 以伺服器本地時間（例如台灣時間）記錄註冊時間
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.now)
    is_admin = db.Column(db.Boolean, default=False)
    suspended = db.Column(db.Boolean, default=False)

    posts = db.relationship("Post", backref="author", lazy="dynamic", foreign_keys="Post.author_id")
    replies = db.relationship("Reply", backref="author", lazy="dynamic", foreign_keys="Reply.author_id")


class Post(db.Model):
    __tablename__ = "posts"
    id = db.Column(db.String(64), primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    content = db.Column(db.Text, nullable=True)
    author_id = db.Column(db.String(64), db.ForeignKey("users.id"), nullable=False)
    # 以伺服器本地時間記錄發文時間
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.now)
    sort_order = db.Column(db.Integer, default=0, nullable=False)  # 管理員可調順序，數字小者排前面

    replies = db.relationship("Reply", backref="post", lazy="dynamic", order_by="Reply.created_at", cascade="all, delete-orphan")
    likes = db.relationship("Like", backref="post", lazy="dynamic", cascade="all, delete-orphan")


class Reply(db.Model):
    __tablename__ = "replies"
    id = db.Column(db.String(64), primary_key=True)
    post_id = db.Column(db.String(64), db.ForeignKey("posts.id"), nullable=False)
    content = db.Column(db.Text, nullable=False)
    mood = db.Column(db.String(20), nullable=True)
    author_id = db.Column(db.String(64), db.ForeignKey("users.id"), nullable=False)
    # 以伺服器本地時間記錄回覆時間
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.now)


class Like(db.Model):
    __tablename__ = "likes"
    post_id = db.Column(db.String(64), db.ForeignKey("posts.id"), nullable=False, primary_key=True)
    user_id = db.Column(db.String(64), db.ForeignKey("users.id"), nullable=False, primary_key=True)
