from enum import StrEnum


class UserRole(StrEnum):
    APPLICANT = "applicant"
    SECRETARY = "secretary"
    REVIEWER = "reviewer"
    MANAGER = "manager"
    ADMIN = "admin"


class StudyForm(StrEnum):
    FULL_TIME = "full_time"
    PART_TIME = "part_time"
    DISTANCE = "distance"


class AdmissionBasis(StrEnum):
    BUDGET = "budget"
    PAID = "paid"


class ApplicationStatus(StrEnum):
    DRAFT = "draft"
    SUBMITTED = "submitted"
    UNDER_REVIEW = "under_review"
    NEEDS_CORRECTION = "needs_correction"
    ENROLLED = "enrolled"
    REJECTED = "rejected"
    RESERVE = "reserve"
    WITHDRAWN = "withdrawn"


class DocumentStatus(StrEnum):
    UPLOADED = "uploaded"
    VERIFIED = "verified"
    NEEDS_CORRECTION = "needs_correction"
