import re
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models.enums import AdmissionBasis, StudyForm, UserRole
from app.security import validate_password


class AdminUserCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=10, max_length=72)
    role: UserRole

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        normalized = value.strip().lower()
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", normalized):
            raise ValueError("Укажите корректный адрес электронной почты.")
        return normalized

    @field_validator("password")
    @classmethod
    def validate_password_value(cls, value: str) -> str:
        validate_password(value)
        return value


class AdminUserRoleUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role: UserRole


class AdminUserActiveUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    is_active: bool


class SpecialtyCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str = Field(min_length=1, max_length=30)
    name: str = Field(min_length=1, max_length=255)
    study_forms: list[StudyForm] = Field(min_length=1)

    @field_validator("code", "name")
    @classmethod
    def strip_required_text(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Поле не может быть пустым.")
        return normalized

    @field_validator("study_forms")
    @classmethod
    def unique_study_forms(cls, value: list[StudyForm]) -> list[StudyForm]:
        if len(set(value)) != len(value):
            raise ValueError("Формы обучения не должны повторяться.")
        return value


class SpecialtyUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str | None = Field(default=None, min_length=1, max_length=30)
    name: str | None = Field(default=None, min_length=1, max_length=255)
    is_active: bool | None = None

    @field_validator("code", "name")
    @classmethod
    def strip_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        if not normalized:
            raise ValueError("Поле не может быть пустым.")
        return normalized


class SpecialtyFormsUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    study_forms: list[StudyForm] = Field(min_length=1)

    @field_validator("study_forms")
    @classmethod
    def unique_study_forms(cls, value: list[StudyForm]) -> list[StudyForm]:
        if len(set(value)) != len(value):
            raise ValueError("Формы обучения не должны повторяться.")
        return value


class AdmissionPlanCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    specialty_id: int = Field(gt=0)
    study_form: StudyForm
    basis: AdmissionBasis
    seats: int = Field(ge=0, le=100000)


class AdmissionPlanUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    seats: int = Field(ge=0, le=100000)
