from datetime import date, datetime

from sqlalchemy import String, Date, DateTime, Float, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class Student(Base):
    """Primary metadata record. The embedding itself is NOT stored here --
    it lives in the vector store, referenced by `student_id`."""

    __tablename__ = "students"

    # The roll number is the stable public identifier used everywhere.
    # Do not generate a second opaque UUID for a student.
    student_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    roll_number: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    email: Mapped[str] = mapped_column(String(120), nullable=False, unique=True)
    role: Mapped[str] = mapped_column(String(32), default="student")
    embedding_quality_score: Mapped[float] = mapped_column(Float, default=0.0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class Attendance(Base):
    """One present mark per student for a calendar day."""

    __tablename__ = "attendance"
    __table_args__ = (UniqueConstraint("student_id", "attendance_date", name="uq_attendance_student_date"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    student_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    attendance_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    marked_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)
