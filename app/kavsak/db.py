from contextlib import contextmanager

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from .config import ayarlar


class Base(DeclarativeBase):
    pass


_engine = None
_Oturum = None


def engine():
    global _engine, _Oturum
    if _engine is None:
        url = ayarlar().DATABASE_URL
        kw = {"pool_pre_ping": True, "future": True}
        if url.startswith("postgresql"):
            kw["connect_args"] = {"connect_timeout": 3}
        _engine = create_engine(url, **kw)
        _Oturum = sessionmaker(bind=_engine, expire_on_commit=False)
    return _engine


def Oturum():
    engine()
    return _Oturum()


def get_db():
    db = Oturum()
    try:
        yield db
    finally:
        db.close()


@contextmanager
def oturum():
    db = Oturum()
    try:
        yield db
    finally:
        db.close()
