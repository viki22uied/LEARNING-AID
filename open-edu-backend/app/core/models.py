import uuid
from datetime import datetime, timezone
from typing import List, Optional

from sqlalchemy import (
    JSON,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    LargeBinary,
    String,
    Text,
    TypeDecorator,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class UtcDateTime(TypeDecorator):
    """SQLite drops time zones, so put UTC back when reading."""

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_result_value(self, value, dialect):
        return value.replace(tzinfo=timezone.utc) if value and value.tzinfo is None else value


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Resource(Base):
    __tablename__ = "resources"
    __table_args__ = (UniqueConstraint("url", name="uq_resources_url"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    title: Mapped[str] = mapped_column(String(500))
    type: Mapped[str] = mapped_column(String(50), index=True)
    url: Mapped[str] = mapped_column(String(1000))
    description: Mapped[str] = mapped_column(Text, default="")
    license_type: Mapped[str] = mapped_column(String(100), index=True)
    license_url: Mapped[Optional[str]] = mapped_column(Text)
    source_platform: Mapped[str] = mapped_column(String(100), index=True)
    authors: Mapped[List[str]] = mapped_column(JSON, default=list)
    tags: Mapped[List[str]] = mapped_column(JSON, default=list)
    subject_areas: Mapped[List[str]] = mapped_column(JSON, default=list)
    difficulty_level: Mapped[Optional[str]] = mapped_column(String(20), index=True)
    language: Mapped[str] = mapped_column(String(10), default="en", index=True)
    published_at: Mapped[Optional[datetime]] = mapped_column(UtcDateTime)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(UtcDateTime, default=utcnow, onupdate=utcnow)

    chunks: Mapped[List["TextChunk"]] = relationship(
        back_populates="resource", cascade="all, delete-orphan", passive_deletes=True
    )


class TextChunk(Base):
    """A searchable passage. Its id is also the id of its vector in the vector store."""

    __tablename__ = "text_chunks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    resource_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("resources.id", ondelete="CASCADE"), index=True
    )
    chunk_index: Mapped[int] = mapped_column(Integer)
    chunk_text: Mapped[str] = mapped_column(Text)
    embedding: Mapped[bytes] = mapped_column(LargeBinary)  # float32, normalised
    embedding_model: Mapped[str] = mapped_column(String(200))

    resource: Mapped[Resource] = relationship(back_populates="chunks")


class HarvestJob(Base):
    __tablename__ = "harvest_jobs"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    source: Mapped[str] = mapped_column(String(100))
    subjects: Mapped[List[str]] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String(20), index=True)
    resources_found: Mapped[int] = mapped_column(Integer, default=0)
    resources_saved: Mapped[int] = mapped_column(Integer, default=0)
    errors: Mapped[List[str]] = mapped_column(JSON, default=list)
    duration_seconds: Mapped[Optional[float]] = mapped_column(Float)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(UtcDateTime, default=utcnow, onupdate=utcnow)
    completed_at: Mapped[Optional[datetime]] = mapped_column(UtcDateTime)
