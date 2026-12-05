import os
import uuid
from datetime import date, datetime
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.database import get_db
from app.dependencies import require_roles
from app.models.entities import (
    AdmissionPlan,
    ApplicantBenefit,
    ApplicantDocument,
    ApplicantProfile,
    Application,
    ExamScore,
    HistoryEntry,
    Specialty,
    SpecialtyStudyOption,
    User,
)
from app.models.enums import (
    ApplicationStatus,
    DocumentStatus,
    UserRole,
)
from app.schemas.applicant import (
    ApplicantBenefitCreate,
    ApplicantProfileUpdate,
    ApplicationCreate,
    ExamScoresUpdate,
)
from app.services.statuses import InvalidStatusTransition, change_application_status

router = APIRouter(prefix="/applicant", tags=["Личный кабинет абитуриента"])
MAX_DOCUMENT_SIZE = 5 * 1024 * 1024
_ALLOWED_FILE_TYPES = {
    ".pdf": ("application/pdf", lambda content: content.startswith(b"%PDF-")),
    ".jpg": ("image/jpeg", lambda content: content.startswith(b"\xff\xd8\xff")),
    ".png": ("image/png", lambda content: content.startswith(b"\x89PNG\r\n\x1a\n")),
}


def _get_profile(db: Session, user: User) -> ApplicantProfile:
    profile = db.scalar(
        select(ApplicantProfile).where(ApplicantProfile.user_id == user.id)
    )
    if profile is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Карточка абитуриента не найдена.",
        )
    return profile


def _json_value(value: Any) -> Any:
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    return value


def _profile_data(profile: ApplicantProfile) -> dict[str, Any]:
    return {
        column.key: _json_value(getattr(profile, column.key))
        for column in ApplicantProfile.__mapper__.column_attrs
    }


def _document_data(document: ApplicantDocument) -> dict[str, Any]:
    return {
        "id": document.id,
        "application_id": document.application_id,
        "benefit_id": document.benefit_id,
        "document_type": document.document_type,
        "original_filename": document.original_filename,
        "size_bytes": document.size_bytes,
        "status": document.status.value,
        "review_comment": document.review_comment,
        "uploaded_at": _json_value(document.created_at),
    }


def _application_data(application: Application) -> dict[str, Any]:
    return {
        "id": application.id,
        "specialty_id": application.specialty_id,
        "specialty_code": application.specialty.code,
        "specialty_name": application.specialty.name,
        "study_form": application.study_form.value,
        "basis": application.basis.value,
        "priority": application.priority,
        "status": application.status.value,
        "submitted_at": _json_value(application.submitted_at),
        "documents": [
            _document_data(document) for document in application.documents
        ],
    }


def _owned_application(db: Session, profile_id: int, application_id: int) -> Application:
    application = db.scalar(
        select(Application).where(
            Application.id == application_id,
            Application.applicant_id == profile_id,
        )
    )
    if application is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Заявление не найдено.",
        )
    return application


@router.get("/")
def applicant_dashboard(
    user: User = Depends(require_roles(UserRole.APPLICANT)),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    profile = _get_profile(db, user)
    applications = db.scalars(
        select(Application)
        .where(Application.applicant_id == profile.id)
        .order_by(Application.priority)
    ).all()
    documents = db.scalars(
        select(ApplicantDocument)
        .where(ApplicantDocument.applicant_id == profile.id)
        .order_by(ApplicantDocument.created_at.desc())
    ).all()
    benefits = db.scalars(
        select(ApplicantBenefit)
        .where(ApplicantBenefit.applicant_id == profile.id)
        .order_by(ApplicantBenefit.id)
    ).all()
    scores = db.scalars(
        select(ExamScore)
        .where(ExamScore.applicant_id == profile.id)
        .order_by(ExamScore.subject)
    ).all()
    return {
        "profile": _profile_data(profile),
        "applications": [_application_data(application) for application in applications],
        "documents": [_document_data(document) for document in documents],
        "benefits": [
            {"id": benefit.id, "category": benefit.category, "details": benefit.details}
            for benefit in benefits
        ],
        "exam_scores": [
            {"id": score.id, "subject": score.subject, "score": score.score}
            for score in scores
        ],
    }


@router.get("/specialties")
def list_specialties(
    user: User = Depends(require_roles(UserRole.APPLICANT)),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    specialties = db.scalars(
        select(Specialty)
        .options(
            selectinload(Specialty.study_options),
            selectinload(Specialty.admission_plans),
        )
        .where(Specialty.is_active.is_(True))
        .order_by(Specialty.code)
    ).all()
    return [
        {
            "id": specialty.id,
            "code": specialty.code,
            "name": specialty.name,
            "study_options": [
                {
                    "study_form": option.study_form.value,
                    "plans": [
                        {"basis": plan.basis.value, "seats": plan.seats}
                        for plan in specialty.admission_plans
                        if plan.study_form == option.study_form
                    ],
                }
                for option in specialty.study_options
            ],
        }
        for specialty in specialties
    ]


@router.patch("/profile")
def update_profile(
    payload: ApplicantProfileUpdate,
    user: User = Depends(require_roles(UserRole.APPLICANT)),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    profile = _get_profile(db, user)
    changes = payload.model_dump(exclude_unset=True)
    for field_name, new_value in changes.items():
        old_value = getattr(profile, field_name)
        if old_value == new_value:
            continue
        setattr(profile, field_name, new_value)
        db.add(
            HistoryEntry(
                applicant_id=profile.id,
                actor_id=user.id,
                field_name=field_name,
                old_value=_json_value(old_value),
                new_value=_json_value(new_value),
            )
        )
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="СНИЛС уже указан в другой карточке.",
        ) from error
    db.refresh(profile)
    return _profile_data(profile)


@router.put("/exam-scores")
def update_exam_scores(
    payload: ExamScoresUpdate,
    user: User = Depends(require_roles(UserRole.APPLICANT)),
    db: Session = Depends(get_db),
) -> dict[str, list[dict[str, Any]]]:
    profile = _get_profile(db, user)
    normalized_subjects = [score.subject.strip().casefold() for score in payload.scores]
    if any(not subject for subject in normalized_subjects):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Укажите предмет для каждого результата ЕГЭ.",
        )
    if len(set(normalized_subjects)) != len(normalized_subjects):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Предметы ЕГЭ не должны повторяться.",
        )

    previous_scores = {score.subject: score.score for score in profile.exam_scores}
    new_scores = {item.subject.strip(): item.score for item in payload.scores}
    for subject in set(previous_scores) | set(new_scores):
        old_value = previous_scores.get(subject)
        new_value = new_scores.get(subject)
        if old_value != new_value:
            db.add(
                HistoryEntry(
                    applicant_id=profile.id,
                    actor_id=user.id,
                    field_name=f"exam_score:{subject}",
                    old_value=None if old_value is None else str(old_value),
                    new_value=None if new_value is None else str(new_value),
                )
            )

    profile.exam_scores.clear()
    profile.exam_scores.extend(
        ExamScore(applicant_id=profile.id, subject=subject, score=score)
        for subject, score in new_scores.items()
    )
    db.commit()
    return {
        "scores": [
            {"subject": score.subject, "score": score.score}
            for score in profile.exam_scores
        ]
    }


@router.post("/benefits", status_code=status.HTTP_201_CREATED)
def create_benefit(
    payload: ApplicantBenefitCreate,
    user: User = Depends(require_roles(UserRole.APPLICANT)),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    profile = _get_profile(db, user)
    benefit = ApplicantBenefit(
        applicant_id=profile.id,
        category=payload.category.strip(),
        details=payload.details,
    )
    db.add(benefit)
    db.flush()
    db.add(
        HistoryEntry(
            applicant_id=profile.id,
            actor_id=user.id,
            field_name="benefit",
            new_value=f"{benefit.id}:{benefit.category}",
        )
    )
    db.commit()
    db.refresh(benefit)
    return {"id": benefit.id, "category": benefit.category, "details": benefit.details}


@router.delete("/benefits/{benefit_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_benefit(
    benefit_id: int,
    user: User = Depends(require_roles(UserRole.APPLICANT)),
    db: Session = Depends(get_db),
) -> None:
    profile = _get_profile(db, user)
    benefit = db.scalar(
        select(ApplicantBenefit).where(
            ApplicantBenefit.id == benefit_id,
            ApplicantBenefit.applicant_id == profile.id,
        )
    )
    if benefit is None:
        raise HTTPException(status_code=404, detail="Льгота не найдена.")
    db.add(
        HistoryEntry(
            applicant_id=profile.id,
            actor_id=user.id,
            field_name="benefit",
            old_value=f"{benefit.id}:{benefit.category}",
        )
    )
    db.delete(benefit)
    db.commit()


@router.post("/applications", status_code=status.HTTP_201_CREATED)
def create_application(
    payload: ApplicationCreate,
    user: User = Depends(require_roles(UserRole.APPLICANT)),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    profile = _get_profile(db, user)
    specialty = db.scalar(
        select(Specialty).where(
            Specialty.id == payload.specialty_id, Specialty.is_active.is_(True)
        )
    )
    if specialty is None:
        raise HTTPException(status_code=404, detail="Специальность не найдена.")

    option_exists = db.scalar(
        select(SpecialtyStudyOption.id).where(
            SpecialtyStudyOption.specialty_id == specialty.id,
            SpecialtyStudyOption.study_form == payload.study_form,
        )
    )
    if option_exists is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Для специальности недоступна выбранная форма обучения.",
        )
    plan_exists = db.scalar(
        select(AdmissionPlan.id).where(
            AdmissionPlan.specialty_id == specialty.id,
            AdmissionPlan.study_form == payload.study_form,
            AdmissionPlan.basis == payload.basis,
        )
    )
    if plan_exists is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Для выбранных специальности, формы и основы нет плана приёма.",
        )

    application = Application(
        applicant_id=profile.id,
        specialty_id=specialty.id,
        study_form=payload.study_form,
        basis=payload.basis,
        priority=payload.priority,
        status=ApplicationStatus.DRAFT,
    )
    db.add(application)
    try:
        db.flush()
        db.add(
            HistoryEntry(
                applicant_id=profile.id,
                application_id=application.id,
                actor_id=user.id,
                field_name="application",
                new_value=f"{specialty.code}; приоритет {payload.priority}",
            )
        )
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Заявление с таким приоритетом уже существует.",
        ) from error
    db.refresh(application)
    return _application_data(application)


@router.post("/applications/{application_id}/submit")
def submit_application(
    application_id: int,
    user: User = Depends(require_roles(UserRole.APPLICANT)),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    profile = _get_profile(db, user)
    application = _owned_application(db, profile.id, application_id)
    try:
        change_application_status(
            application,
            ApplicationStatus.SUBMITTED,
            actor_id=user.id,
            comment="Заявление подано абитуриентом.",
        )
    except InvalidStatusTransition as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    db.commit()
    return {"id": application.id, "status": application.status.value}


@router.post("/applications/{application_id}/withdraw")
def withdraw_application(
    application_id: int,
    user: User = Depends(require_roles(UserRole.APPLICANT)),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    profile = _get_profile(db, user)
    application = _owned_application(db, profile.id, application_id)
    try:
        change_application_status(
            application,
            ApplicationStatus.WITHDRAWN,
            actor_id=user.id,
            comment="Заявление отозвано абитуриентом.",
        )
    except InvalidStatusTransition as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    db.commit()
    return {"id": application.id, "status": application.status.value}


@router.post("/documents", status_code=status.HTTP_201_CREATED)
def upload_document(
    file: UploadFile = File(),
    document_type: str = Form(min_length=1, max_length=100),
    application_id: int | None = Form(default=None),
    benefit_id: int | None = Form(default=None),
    user: User = Depends(require_roles(UserRole.APPLICANT)),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    profile = _get_profile(db, user)
    if application_id is not None:
        _owned_application(db, profile.id, application_id)
    if benefit_id is not None:
        benefit_exists = db.scalar(
            select(ApplicantBenefit.id).where(
                ApplicantBenefit.id == benefit_id,
                ApplicantBenefit.applicant_id == profile.id,
            )
        )
        if benefit_exists is None:
            raise HTTPException(status_code=404, detail="Льгота не найдена.")

    original_filename = (file.filename or "document").replace("\\", "/").rsplit("/", 1)[-1]
    extension = Path(original_filename).suffix.lower()
    file_type = _ALLOWED_FILE_TYPES.get(extension)
    if file_type is None:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Разрешены только файлы PDF, JPG и PNG.",
        )

    content = file.file.read(MAX_DOCUMENT_SIZE + 1)
    if not content:
        raise HTTPException(status_code=422, detail="Файл пуст.")
    if len(content) > MAX_DOCUMENT_SIZE:
        raise HTTPException(status_code=413, detail="Размер файла превышает 5 МБ.")
    content_type, signature_check = file_type
    if not signature_check(content):
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Содержимое файла не соответствует его формату.",
        )

    upload_dir = Path(os.getenv("UPLOAD_DIR", "uploads")).resolve()
    upload_dir.mkdir(parents=True, exist_ok=True)
    stored_filename = f"{uuid.uuid4().hex}{extension}"
    destination = upload_dir / stored_filename
    destination.write_bytes(content)

    document = ApplicantDocument(
        applicant_id=profile.id,
        application_id=application_id,
        benefit_id=benefit_id,
        document_type=document_type.strip(),
        original_filename=original_filename[:255],
        stored_filename=stored_filename,
        content_type=content_type,
        size_bytes=len(content),
        status=DocumentStatus.UPLOADED,
    )
    db.add(document)
    try:
        db.flush()
        db.add(
            HistoryEntry(
                applicant_id=profile.id,
                application_id=application_id,
                actor_id=user.id,
                field_name="document",
                new_value=f"{document.id}:{document.document_type}",
            )
        )
        db.commit()
    except Exception:
        db.rollback()
        destination.unlink(missing_ok=True)
        raise
    db.refresh(document)
    return _document_data(document)


@router.get("/documents/{document_id}")
def download_document(
    document_id: int,
    user: User = Depends(require_roles(UserRole.APPLICANT)),
    db: Session = Depends(get_db),
) -> FileResponse:
    profile = _get_profile(db, user)
    document = db.scalar(
        select(ApplicantDocument).where(
            ApplicantDocument.id == document_id,
            ApplicantDocument.applicant_id == profile.id,
        )
    )
    if document is None:
        raise HTTPException(status_code=404, detail="Документ не найден.")

    upload_dir = Path(os.getenv("UPLOAD_DIR", "uploads")).resolve()
    file_path = (upload_dir / document.stored_filename).resolve()
    if file_path.parent != upload_dir or not file_path.is_file():
        raise HTTPException(status_code=404, detail="Файл документа не найден.")
    return FileResponse(
        file_path,
        media_type=document.content_type,
        filename=document.original_filename,
    )
