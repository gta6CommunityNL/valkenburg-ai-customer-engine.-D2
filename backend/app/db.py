from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker, DeclarativeBase
from app.config import settings

database_url = make_url(settings.database_url)
connect_args = {}
if database_url.drivername.startswith("postgresql") and database_url.host not in {
    "localhost", "127.0.0.1", "::1", "db"
}:
    connect_args["sslmode"] = "require"
elif database_url.drivername.startswith("sqlite"):
    connect_args["check_same_thread"] = False

engine = create_engine(settings.database_url, pool_pre_ping=True, connect_args=connect_args)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)

class Base(DeclarativeBase):
    pass

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
