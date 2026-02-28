from sqlalchemy import (
    Column, Integer, BigInteger, String, Boolean, DateTime, ForeignKey,
)
from sqlalchemy.orm import declarative_base, relationship
from datetime import datetime, timezone

Base = declarative_base()


class Community(Base):
    __tablename__ = 'communities'

    id = Column(Integer, primary_key=True, autoincrement=True)
    group_id = Column(BigInteger, unique=True, nullable=False)
    token = Column(String, nullable=False)
    name = Column(String, default='')
    is_active = Column(Boolean, default=True)
    added_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    chats = relationship('Chat', back_populates='community', cascade='all, delete-orphan')


class Chat(Base):
    __tablename__ = 'chats'

    id = Column(Integer, primary_key=True, autoincrement=True)
    community_id = Column(Integer, ForeignKey('communities.id'), nullable=False)
    peer_id = Column(BigInteger, nullable=False)
    is_active = Column(Boolean, default=True)

    community = relationship('Community', back_populates='chats')


class BroadcastMessage(Base):
    """Хранит последнее рассылочное сообщение в каждой беседе."""
    __tablename__ = 'broadcast_messages'

    id = Column(Integer, primary_key=True, autoincrement=True)
    community_id = Column(Integer, ForeignKey('communities.id'), nullable=False)
    peer_id = Column(BigInteger, nullable=False)
    message_id = Column(BigInteger, nullable=True)
    conversation_message_id = Column(BigInteger, nullable=True)
    sent_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
