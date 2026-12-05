from sqlalchemy import create_engine
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
import os

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://postgres:postgres@localhost:5432/institutes_db")

# Seamless cloud failover: If DATABASE_URL points to an expired Render PostgreSQL instance,
# automatically switch to the new active Render database (khatwa-db-new)
EXPIRED_HOSTS = (
    "dpg-d9dqfi37uimc73c1t5qg-a",
    "dpg-dbjimsoae00c73ebnao0-a",
)
NEW_LIVE_RENDER_DB = "postgresql://khatwa_db_new_user:eqCBrQ5RcsHQOWxFB8g58JrtUCZaAYQ7@dpg-dca3st59el5s7384l5cg-a/khatwa_db_new"

if any(host in DATABASE_URL for host in EXPIRED_HOSTS):
    DATABASE_URL = NEW_LIVE_RENDER_DB

engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

# Dependency to get database session
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
