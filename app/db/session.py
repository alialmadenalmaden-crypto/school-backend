from sqlalchemy import create_engine
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
import os

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://postgres:postgres@localhost:5432/institutes_db")

# Seamless cloud failover: If DATABASE_URL points to the expired Render PostgreSQL instance,
# automatically switch to the new active Render database
EXPIRED_HOST = "dpg-d9dqfi37uimc73c1t5qg-a"
NEW_LIVE_RENDER_DB = "postgresql://institutes_db_nq3g_user:EIaOMxBV9NTfSHap02XNgKpP3OYCyeF0@dpg-dbjimsoae00c73ebnao0-a/institutes_db_nq3g"

if EXPIRED_HOST in DATABASE_URL:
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
