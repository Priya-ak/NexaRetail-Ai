import warnings
from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, sessionmaker
from .config import settings

# SQLite stores NUMERIC as float; values are quantised to 2dp at write time. PostgreSQL is exact.
warnings.filterwarnings("ignore", message=r".*does \*not\* support Decimal.*")
warnings.filterwarnings("ignore", category=DeprecationWarning, message=r".*utcnow.*")

_is_sqlite = settings.database_url.startswith("sqlite")
engine = create_engine(
    settings.database_url,
    connect_args={"check_same_thread": False} if _is_sqlite else {},
    pool_pre_ping=not _is_sqlite,       # drop dead connections (e.g. after a serverless database suspended)
    **({} if _is_sqlite else {"pool_recycle": 240, "pool_size": 5, "max_overflow": 5}),
)

if _is_sqlite:
    @event.listens_for(engine, "connect")
    def _pragmas(conn, _):  # enforce FKs, better concurrency
        cur = conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.execute("PRAGMA journal_mode=WAL")
        cur.close()

SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
