import os

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from models import Base


# всегда использовался один и тот же файл bot.db рядом с кодом.
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATABASE_URL = 'sqlite:///' + os.path.join(BASE_DIR, 'bot.db').replace('\\', '/')

engine = create_engine(DATABASE_URL, echo=False)
SessionLocal = sessionmaker(bind=engine)


def init_db():
    Base.metadata.create_all(engine)


def get_session():
    return SessionLocal()
