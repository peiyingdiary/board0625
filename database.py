# -*- coding: utf-8 -*-
"""Flask-SQLAlchemy 實例，供 app 與 models 共用，避免循環引用。"""
from flask_sqlalchemy import SQLAlchemy
db = SQLAlchemy()
