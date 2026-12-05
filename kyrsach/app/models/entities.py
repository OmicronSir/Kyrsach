from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    JSON,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin
from app.models.enums import (
    AdmissionBasis,
    ApplicationStatus,
    DocumentStatus,
    StudyForm,
    UserRole,
)


class User(TimestampMixin, Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(320), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[UserRole] = mapped_column(
        Enum(UserRole, native_enum=False, length=20),
        default=UserRole.APPLICANT,
        nullable=False,
    )
    is_active: Mapped[bool] = mapped_column(default=True, nullable=False)

    applicant_profile: Mapped["ApplicantProfile | None"] = relationship(
        back_populates="user", uselist=False
    )
    reviewed_documents: Mapped[list["ApplicantDocument"]] = relationship(
        back_populates="reviewer", foreign_keys="ApplicantDocument.reviewed_by_id"
    )
    history_entries: Mapped[list["HistoryEntry"]] = relationship(
        back_populates="actor", foreign_keys="HistoryEntry.actor_id"
    )


class ApplicantProfile(TimestampMixin, Base):
    __tablename__ = "applicant_profiles"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    last_name: Mapped[str | None] = mapped_column(String(100))
    first_name: Mapped[str | None] = mapped_column(String(100))
    middle_name: Mapped[str | None] = mapped_column(String(100))
    birth_date: Mapped[date | None] = mapped_column(Date)
    birth_place: Mapped[str | None] = mapped_column(String(255))
    gender: Mapped[str | None] = mapped_column(String(30))
    citizenship: Mapped[str | None] = mapped_column(String(100))

    passport_series: Mapped[str | None] = mapped_column(String(10))
    passport_number: Mapped[str | None] = mapped_column(String(20))
    passport_issued_by: Mapped[str | None] = mapped_column(Text)
    passport_issue_date: Mapped[date | None] = mapped_column(Date)
    passport_department_code: Mapped[str | None] = mapped_column(String(20))
    snils: Mapped[str | None] = mapped_column(String(14), unique=True)

    phone: Mapped[str | None] = mapped_column(String(30), index=True)
    contact_email: Mapped[str | None] = mapped_column(String(320))
    registration_address: Mapped[str | None] = mapped_column(Text)
    residential_address: Mapped[str | None] = mapped_column(Text)
    address_same_as_registration: Mapped[bool] = mapped_column(
        default=False, nullable=False
    )

    education_document: Mapped[str | None] = mapped_column(String(255))
    educational_institution: Mapped[str | None] = mapped_column(String(255))
    graduation_year: Mapped[int | None] = mapped_column(Integer)
    individual_achievement_points: Mapped[int] = mapped_column(
        Integer, default=0, nullable=False
    )

    user: Mapped[User] = relationship(back_populates="applicant_profile")
    exam_scores: Mapped[list["ExamScore"]] = relationship(
        back_populates="applicant", cascade="all, delete-orphan"
    )
    benefits: Mapped[list["ApplicantBenefit"]] = relationship(
        back_populates="applicant", cascade="all, delete-orphan"
    )
    applications: Mapped[list["Application"]] = relationship(
        back_populates="applicant", cascade="all, delete-orphan"
    )
    documents: Mapped[list["ApplicantDocument"]] = relationship(
        back_populates="applicant", cascade="all, delete-orphan"
    )
    history_entries: Mapped[list["HistoryEntry"]] = relationship(
        back_populates="applicant", cascade="all, delete-orphan"
    )


class ExamScore(Base):
    __tablename__ = "exam_scores"
    __table_args__ = (
        CheckConstraint("score >= 0 AND score <= 100", name="ck_exam_score_range"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    applicant_id: Mapped[int] = mapped_column(
        ForeignKey("applicant_profiles.id", ondelete="CASCADE"), nullable=False
    )
    subject: Mapped[str] = mapped_column(String(100), nullable=False)
    score: Mapped[int] = mapped_column(Integer, nullable=False)

    applicant: Mapped[ApplicantProfile] = relationship(back_populates="exam_scores")


class ApplicantBenefit(TimestampMixin, Base):
    __tablename__ = "applicant_benefits"

    id: Mapped[int] = mapped_column(primary_key=True)
    applicant_id: Mapped[int] = mapped_column(
        ForeignKey("applicant_profiles.id", ondelete="CASCADE"), nullable=False
    )
    category: Mapped[str] = mapped_column(String(100), nullable=False)
    details: Mapped[str | None] = mapped_column(Text)

    applicant: Mapped[ApplicantProfile] = relationship(back_populates="benefits")
    supporting_documents: Mapped[list["ApplicantDocument"]] = relationship(
        back_populates="benefit"
    )


class Specialty(TimestampMixin, Base):
    __tablename__ = "specialties"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(30), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    is_active: Mapped[bool] = mapped_column(default=True, nullable=False)

    study_options: Mapped[list["SpecialtyStudyOption"]] = relationship(
        back_populates="specialty", cascade="all, delete-orphan"
    )
    admission_plans: Mapped[list["AdmissionPlan"]] = relationship(
        back_populates="specialty", cascade="all, delete-orphan"
    )
    applications: Mapped[list["Application"]] = relationship(
        back_populates="specialty"
    )


class SpecialtyStudyOption(Base):
    __tablename__ = "specialty_study_options"
    __table_args__ = (
        UniqueConstraint("specialty_id", "study_form", name="uq_specialty_study_form"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    specialty_id: Mapped[int] = mapped_column(
        ForeignKey("specialties.id", ondelete="CASCADE"), nullable=False
    )
    study_form: Mapped[StudyForm] = mapped_column(
        Enum(StudyForm, native_enum=False, length=20), nullable=False
    )

    specialty: Mapped[Specialty] = relationship(back_populates="study_options")


class AdmissionPlan(TimestampMixin, Base):
    __tablename__ = "admission_plans"
    __table_args__ = (
        UniqueConstraint(
            "specialty_id", "study_form", "basis", name="uq_admission_plan"
        ),
        CheckConstraint("seats >= 0", name="ck_admission_plan_seats_nonnegative"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    specialty_id: Mapped[int] = mapped_column(
        ForeignKey("specialties.id", ondelete="CASCADE"), nullable=False
    )
    study_form: Mapped[StudyForm] = mapped_column(
        Enum(StudyForm, native_enum=False, length=20), nullable=False
    )
    basis: Mapped[AdmissionBasis] = mapped_column(
        Enum(AdmissionBasis, native_enum=False, length=20), nullable=False
    )
    seats: Mapped[int] = mapped_column(Integer, nullable=False)

    specialty: Mapped[Specialty] = relationship(back_populates="admission_plans")


class Application(TimestampMixin, Base):
    __tablename__ = "applications"
    __table_args__ = (
        UniqueConstraint("applicant_id", "priority", name="uq_applicant_priority"),
        CheckConstraint("priority > 0", name="ck_application_priority_positive"),
        Index("ix_applications_status_submitted", "status", "submitted_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    applicant_id: Mapped[int] = mapped_column(
        ForeignKey("applicant_profiles.id", ondelete="CASCADE"), nullable=False
    )
    specialty_id: Mapped[int] = mapped_column(
        ForeignKey("specialties.id", ondelete="RESTRICT"), nullable=False
    )
    study_form: Mapped[StudyForm] = mapped_column(
        Enum(StudyForm, native_enum=False, length=20), nullable=False
    )
    basis: Mapped[AdmissionBasis] = mapped_column(
        Enum(AdmissionBasis, native_enum=False, length=20), nullable=False
    )
    priority: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[ApplicationStatus] = mapped_column(
        Enum(ApplicationStatus, native_enum=False, length=30),
        default=ApplicationStatus.DRAFT,
        nullable=False,
        index=True,
    )
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    applicant: Mapped[ApplicantProfile] = relationship(back_populates="applications")
    specialty: Mapped[Specialty] = relationship(back_populates="applications")
    documents: Mapped[list["ApplicantDocument"]] = relationship(
        back_populates="application"
    )
    history_entries: Mapped[list["HistoryEntry"]] = relationship(
        back_populates="application"
    )


class ApplicantDocument(TimestampMixin, Base):
    __tablename__ = "applicant_documents"
    __table_args__ = (
        CheckConstraint("size_bytes > 0 AND size_bytes <= 5242880", name="ck_document_size"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    applicant_id: Mapped[int] = mapped_column(
        ForeignKey("applicant_profiles.id", ondelete="CASCADE"), nullable=False
    )
    application_id: Mapped[int | None] = mapped_column(
        ForeignKey("applications.id", ondelete="CASCADE")
    )
    benefit_id: Mapped[int | None] = mapped_column(
        ForeignKey("applicant_benefits.id", ondelete="SET NULL")
    )
    document_type: Mapped[str] = mapped_column(String(100), nullable=False)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    stored_filename: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    content_type: Mapped[str] = mapped_column(String(100), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[DocumentStatus] = mapped_column(
        Enum(DocumentStatus, native_enum=False, length=30),
        default=DocumentStatus.UPLOADED,
        nullable=False,
    )
    review_comment: Mapped[str | None] = mapped_column(Text)
    reviewed_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    applicant: Mapped[ApplicantProfile] = relationship(back_populates="documents")
    application: Mapped[Application | None] = relationship(back_populates="documents")
    benefit: Mapped[ApplicantBenefit | None] = relationship(
        back_populates="supporting_documents"
    )
    reviewer: Mapped[User | None] = relationship(
        back_populates="reviewed_documents", foreign_keys=[reviewed_by_id]
    )


class HistoryEntry(Base):
    __tablename__ = "history_entries"
    __table_args__ = (Index("ix_application_history_created_at", "created_at"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    applicant_id: Mapped[int] = mapped_column(
        ForeignKey("applicant_profiles.id", ondelete="CASCADE"), nullable=False
    )
    application_id: Mapped[int | None] = mapped_column(
        ForeignKey("applications.id", ondelete="SET NULL")
    )
    actor_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    field_name: Mapped[str] = mapped_column(String(100), nullable=False)
    old_value: Mapped[str | None] = mapped_column(Text)
    new_value: Mapped[str | None] = mapped_column(Text)
    comment: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False
    )

    applicant: Mapped[ApplicantProfile] = relationship(back_populates="history_entries")
    application: Mapped[Application | None] = relationship(
        back_populates="history_entries"
    )
    actor: Mapped[User | None] = relationship(
        back_populates="history_entries", foreign_keys=[actor_id]
    )


class ImportBatch(Base):
    __tablename__ = "import_batches"

    id: Mapped[int] = mapped_column(primary_key=True)
    created_by_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    valid_rows: Mapped[list[dict[str, str]]] = mapped_column(JSON, nullable=False)
    errors: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False
    )
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
