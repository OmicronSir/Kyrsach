import re
from typing import Self

from pydantic import BaseModel, Field, field_validator, model_validator

from app.models.enums import ApplicationStatus, DocumentStatus
from app.schemas.applicant import ApplicantProfileUpdate
from app.security import validate_password


class StaffApplicantUpdate(ApplicantProfileUpdate):
    individual_achievement_points: int | None = Field(default=None, ge=0, le=100)


class StaffApplicantCreate(StaffApplicantUpdate):
    email: str = Field(min_length=3, max_length=320)
    temporary_password: str = Field(min_length=10, max_length=72)
    last_name: str = Field(min_length=1, max_length=100)
    first_name: str = Field(min_length=1, max_length=100)

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        normalized = value.strip().lower()
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", normalized):
            raise ValueError("Укажите корректный адрес электронной почты.")
        return normalized

    @field_validator("temporary_password")
    @classmethod
    def validate_temporary_password(cls, value: str) -> str:
        validate_password(value)
        return value


class ApplicationStatusUpdate(BaseModel):
    status: ApplicationStatus
    comment: str = Field(min_length=1, max_length=1000)

    @field_validator("comment")
    @classmethod
    def validate_comment(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Добавьте комментарий к смене статуса.")
        return normalized


class DocumentReviewUpdate(BaseModel):
    status: DocumentStatus
    comment: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def validate_review(self) -> Self:
        if self.status == DocumentStatus.UPLOADED:
            raise ValueError("Проверка может установить статус «проверен» или «нужна доработка».")
        if self.status == DocumentStatus.NEEDS_CORRECTION and not (self.comment or "").strip():
            raise ValueError("Укажите, что абитуриенту нужно исправить.")
        if self.comment is not None:
            self.comment = self.comment.strip()
        return self
