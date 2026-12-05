import re
from datetime import date

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.enums import AdmissionBasis, StudyForm


class ApplicantProfileUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    last_name: str | None = Field(default=None, max_length=100)
    first_name: str | None = Field(default=None, max_length=100)
    middle_name: str | None = Field(default=None, max_length=100)
    birth_date: date | None = None
    birth_place: str | None = Field(default=None, max_length=255)
    gender: str | None = Field(default=None, max_length=30)
    citizenship: str | None = Field(default=None, max_length=100)
    passport_series: str | None = Field(default=None, max_length=10)
    passport_number: str | None = Field(default=None, max_length=20)
    passport_issued_by: str | None = Field(default=None, max_length=2000)
    passport_issue_date: date | None = None
    passport_department_code: str | None = Field(default=None, max_length=20)
    snils: str | None = Field(default=None, max_length=20)
    phone: str | None = Field(default=None, max_length=30)
    contact_email: str | None = Field(default=None, max_length=320)
    registration_address: str | None = Field(default=None, max_length=2000)
    residential_address: str | None = Field(default=None, max_length=2000)
    address_same_as_registration: bool | None = None
    education_document: str | None = Field(default=None, max_length=255)
    educational_institution: str | None = Field(default=None, max_length=255)
    graduation_year: int | None = Field(default=None, ge=1900, le=2100)

    @field_validator("snils")
    @classmethod
    def validate_snils(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        if not re.fullmatch(r"[\d\s-]+", value):
            raise ValueError("СНИЛС должен содержать только цифры, пробелы и дефисы.")
        digits = "".join(character for character in value if character.isdigit())
        if len(digits) != 11:
            raise ValueError("СНИЛС должен содержать 11 цифр.")

        checksum = sum(int(digit) * (9 - index) for index, digit in enumerate(digits[:9]))
        if checksum < 100:
            control_number = checksum
        elif checksum in (100, 101):
            control_number = 0
        else:
            control_number = checksum % 101
        if control_number != int(digits[9:]):
            raise ValueError("Контрольная сумма СНИЛС не совпадает.")
        return f"{digits[:3]}-{digits[3:6]}-{digits[6:9]} {digits[9:]}"

    @field_validator("contact_email")
    @classmethod
    def validate_contact_email(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return value
        normalized = value.strip().lower()
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", normalized):
            raise ValueError("Укажите корректный адрес электронной почты.")
        return normalized


class ExamScoreInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    subject: str = Field(min_length=1, max_length=100)
    score: int = Field(ge=0, le=100)


class ExamScoresUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scores: list[ExamScoreInput] = Field(max_length=20)


class ApplicantBenefitCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    category: str = Field(min_length=1, max_length=100)
    details: str | None = Field(default=None, max_length=2000)


class ApplicationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    specialty_id: int = Field(gt=0)
    study_form: StudyForm
    basis: AdmissionBasis
    priority: int = Field(gt=0, le=20)
