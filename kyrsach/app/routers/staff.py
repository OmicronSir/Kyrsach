import io
import os
import re
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Literal

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse, StreamingResponse
from sqlalchemy import delete, func, or_, select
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
    ImportBatch,
    Specialty,
    SpecialtyStudyOption,
    User,
)
from app.models.enums import (
    AdmissionBasis,
    ApplicationStatus,
    DocumentStatus,
    StudyForm,
    UserRole,
)
from app.schemas.applicant import ApplicantProfileUpdate
from app.schemas.staff import (
    ApplicationStatusUpdate,
    DocumentReviewUpdate,
    StaffApplicantCreate,
    StaffApplicantUpdate,
)
from app.security import hash_password
from app.services.exporting import export_csv, export_xlsx
from app.services.importing import (
    ImportConfirmationError,
    ImportFormatError,
    ImportPreview,
    ImportRow,
    ImportRowError,
    confirm_import,
    preview_import,
)
from app.services.ranking import calculate_ranking
from app.services.statuses import InvalidStatusTransition, change_application_status

router = APIRouter(prefix="/staff", tags=["Работа сотрудников"])
STAFF_ROLES = (
    UserRole.SECRETARY,
    UserRole.REVIEWER,
    UserRole.MANAGER,
    UserRole.ADMIN,
)
REVIEW_ROLES = (UserRole.REVIEWER, UserRole.MANAGER, UserRole.ADMIN)
LEADERSHIP_ROLES = (UserRole.MANAGER, UserRole.ADMIN)
_IMPORT_COLUMNS = (
    "email",
    "last_name",
    "first_name",
    "specialty_code",
    "study_form",
    "basis",
    "priority",
)
_EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _get_profile(db: Session, profile_id: int) -> ApplicantProfile:
    profile = db.get(ApplicantProfile, profile_id)
    if profile is None:
        raise HTTPException(status_code=404, detail="Карточка абитуриента не найдена.")
    return profile


def _profile_data(profile: ApplicantProfile) -> dict[str, Any]:
    return {
        column.key: getattr(profile, column.key).isoformat()
        if isinstance(getattr(profile, column.key), datetime)
        else getattr(profile, column.key).isoformat()
        if hasattr(getattr(profile, column.key), "isoformat")
        else getattr(profile, column.key)
        for column in ApplicantProfile.__mapper__.column_attrs
    }


def _application_filters(
    *,
    q: str | None,
    phone: str | None,
    min_score: int | None,
    max_score: int | None,
    specialty_id: int | None,
    application_status: ApplicationStatus | None,
    study_form: StudyForm | None,
    has_benefit: bool | None,
) -> tuple[Any, Any]:
    score_totals = (
        select(
            ExamScore.applicant_id.label("applicant_id"),
            func.sum(ExamScore.score).label("exam_points"),
        )
        .group_by(ExamScore.applicant_id)
        .subquery()
    )
    total_points = (
        func.coalesce(score_totals.c.exam_points, 0)
        + ApplicantProfile.individual_achievement_points
    )
    statement = (
        select(Application, ApplicantProfile, User.email, Specialty, total_points)
        .select_from(ApplicantProfile)
        .join(User, ApplicantProfile.user_id == User.id)
        .outerjoin(Application, Application.applicant_id == ApplicantProfile.id)
        .outerjoin(Specialty, Application.specialty_id == Specialty.id)
        .outerjoin(score_totals, score_totals.c.applicant_id == ApplicantProfile.id)
    )
    if q and q.strip():
        name_query = f"%{q.strip()}%"
        statement = statement.where(
            or_(
                ApplicantProfile.last_name.ilike(name_query),
                ApplicantProfile.first_name.ilike(name_query),
                ApplicantProfile.middle_name.ilike(name_query),
            )
        )
    if phone and phone.strip():
        statement = statement.where(ApplicantProfile.phone.ilike(f"%{phone.strip()}%"))
    if min_score is not None:
        statement = statement.where(total_points >= min_score)
    if max_score is not None:
        statement = statement.where(total_points <= max_score)
    if specialty_id is not None:
        statement = statement.where(Application.specialty_id == specialty_id)
    if application_status is not None:
        statement = statement.where(Application.status == application_status)
    if study_form is not None:
        statement = statement.where(Application.study_form == study_form)
    if has_benefit is not None:
        benefit_exists = select(ApplicantBenefit.id).where(
            ApplicantBenefit.applicant_id == ApplicantProfile.id
        ).exists()
        statement = statement.where(
            benefit_exists if has_benefit else ~benefit_exists
        )
    return statement, total_points


def _row_data(
    application: Application | None,
    profile: ApplicantProfile,
    email: str,
    specialty: Specialty | None,
    total_points: int,
) -> dict[str, Any]:
    return {
        "application_id": application.id if application else None,
        "applicant_id": profile.id,
        "last_name": profile.last_name or "",
        "first_name": profile.first_name or "",
        "middle_name": profile.middle_name or "",
        "email": email,
        "phone": profile.phone or "",
        "specialty_code": specialty.code if specialty else "",
        "specialty_name": specialty.name if specialty else "",
        "study_form": application.study_form.value if application else "",
        "basis": application.basis.value if application else "",
        "priority": application.priority if application else "",
        "status": application.status.value if application else "no_application",
        "total_points": int(total_points),
        "submitted_at": application.submitted_at.isoformat()
        if application and application.submitted_at
        else "",
    }


def _list_statement(
    *,
    q: str | None,
    phone: str | None,
    min_score: int | None,
    max_score: int | None,
    specialty_id: int | None,
    application_status: ApplicationStatus | None,
    study_form: StudyForm | None,
    has_benefit: bool | None,
    sort_by: Literal["score", "name", "submitted_at"],
    sort_order: Literal["asc", "desc"],
) -> tuple[Any, Any]:
    statement, total_points = _application_filters(
        q=q,
        phone=phone,
        min_score=min_score,
        max_score=max_score,
        specialty_id=specialty_id,
        application_status=application_status,
        study_form=study_form,
        has_benefit=has_benefit,
    )
    direction = "desc" if sort_order == "desc" else "asc"
    if sort_by == "score":
        sort_column = total_points
        order_clause = sort_column.desc() if direction == "desc" else sort_column.asc()
        statement = statement.order_by(order_clause, ApplicantProfile.last_name.asc())
    elif sort_by == "name":
        name_column = func.lower(func.coalesce(ApplicantProfile.last_name, ""))
        order_clause = name_column.desc() if direction == "desc" else name_column.asc()
        statement = statement.order_by(
            order_clause,
            func.lower(func.coalesce(ApplicantProfile.first_name, "")).asc(),
        )
    else:
        order_clause = (
            Application.submitted_at.desc().nullslast()
            if direction == "desc"
            else Application.submitted_at.asc().nullslast()
        )
        statement = statement.order_by(order_clause)
    return statement, total_points


@router.post("/applicants", status_code=status.HTTP_201_CREATED)
def create_applicant(
    payload: StaffApplicantCreate,
    actor: User = Depends(require_roles(*STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    profile_values = payload.model_dump(
        exclude_unset=True, exclude={"email", "temporary_password"}
    )
    profile_values["contact_email"] = profile_values.get("contact_email") or payload.email
    account = User(
        email=payload.email,
        password_hash=hash_password(payload.temporary_password),
        role=UserRole.APPLICANT,
    )
    db.add(account)
    try:
        db.flush()
        profile = ApplicantProfile(user_id=account.id, **profile_values)
        db.add(profile)
        db.flush()
        db.add(
            HistoryEntry(
                applicant_id=profile.id,
                actor_id=actor.id,
                field_name="profile_created",
                new_value="Карточка создана сотрудником.",
            )
        )
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Пользователь или СНИЛС уже существуют.",
        ) from error
    db.refresh(profile)
    result = _profile_data(profile)
    result["email"] = account.email
    return result


@router.get("/applicants")
def list_applicants(
    q: str | None = None,
    phone: str | None = None,
    min_score: int | None = Query(default=None, ge=0),
    max_score: int | None = Query(default=None, ge=0),
    specialty_id: int | None = Query(default=None, gt=0),
    application_status: ApplicationStatus | None = None,
    study_form: StudyForm | None = None,
    has_benefit: bool | None = None,
    sort_by: Literal["score", "name", "submitted_at"] = "score",
    sort_order: Literal["asc", "desc"] = "desc",
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    _: User = Depends(require_roles(*STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    if min_score is not None and max_score is not None and min_score > max_score:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Минимальный балл не может превышать максимальный.",
        )
    statement, _ = _list_statement(
        q=q,
        phone=phone,
        min_score=min_score,
        max_score=max_score,
        specialty_id=specialty_id,
        application_status=application_status,
        study_form=study_form,
        has_benefit=has_benefit,
        sort_by=sort_by,
        sort_order=sort_order,
    )
    total = db.scalar(
        select(func.count()).select_from(statement.order_by(None).subquery())
    ) or 0
    rows = db.execute(statement.offset((page - 1) * page_size).limit(page_size)).all()
    return {
        "items": [
            _row_data(application, profile, email, specialty, total_points)
            for application, profile, email, specialty, total_points in rows
        ],
        "page": page,
        "page_size": page_size,
        "total": total,
        "pages": (total + page_size - 1) // page_size,
    }


@router.get("/applicants/{profile_id}")
def applicant_detail(
    profile_id: int,
    _: User = Depends(require_roles(*STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    profile = _get_profile(db, profile_id)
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
        select(ApplicantBenefit).where(ApplicantBenefit.applicant_id == profile.id)
    ).all()
    scores = db.scalars(
        select(ExamScore).where(ExamScore.applicant_id == profile.id)
    ).all()
    history = db.scalars(
        select(HistoryEntry)
        .where(HistoryEntry.applicant_id == profile.id)
        .order_by(HistoryEntry.created_at.desc())
        .limit(100)
    ).all()
    return {
        "profile": _profile_data(profile),
        "email": profile.user.email,
        "applications": [
            {
                "id": application.id,
                "specialty": application.specialty.name,
                "study_form": application.study_form.value,
                "basis": application.basis.value,
                "priority": application.priority,
                "status": application.status.value,
                "submitted_at": application.submitted_at.isoformat()
                if application.submitted_at
                else None,
            }
            for application in applications
        ],
        "documents": [
            {
                "id": document.id,
                "application_id": document.application_id,
                "benefit_id": document.benefit_id,
                "document_type": document.document_type,
                "original_filename": document.original_filename,
                "status": document.status.value,
                "review_comment": document.review_comment,
                "size_bytes": document.size_bytes,
            }
            for document in documents
        ],
        "benefits": [
            {"id": benefit.id, "category": benefit.category, "details": benefit.details}
            for benefit in benefits
        ],
        "exam_scores": [
            {"subject": score.subject, "score": score.score} for score in scores
        ],
        "history": [
            {
                "id": entry.id,
                "application_id": entry.application_id,
                "actor_id": entry.actor_id,
                "field_name": entry.field_name,
                "old_value": entry.old_value,
                "new_value": entry.new_value,
                "comment": entry.comment,
                "created_at": entry.created_at.isoformat(),
            }
            for entry in history
        ],
    }


@router.patch("/applicants/{profile_id}")
def update_applicant(
    profile_id: int,
    payload: StaffApplicantUpdate,
    actor: User = Depends(require_roles(*STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    profile = _get_profile(db, profile_id)
    for field_name, new_value in payload.model_dump(exclude_unset=True).items():
        old_value = getattr(profile, field_name)
        if old_value == new_value:
            continue
        setattr(profile, field_name, new_value)
        db.add(
            HistoryEntry(
                applicant_id=profile.id,
                actor_id=actor.id,
                field_name=field_name,
                old_value=str(old_value) if old_value is not None else None,
                new_value=str(new_value) if new_value is not None else None,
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


@router.patch("/applications/{application_id}/status")
def update_application_status(
    application_id: int,
    payload: ApplicationStatusUpdate,
    actor: User = Depends(require_roles(*REVIEW_ROLES)),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    application = db.get(Application, application_id)
    if application is None:
        raise HTTPException(status_code=404, detail="Заявление не найдено.")
    if actor.role == UserRole.REVIEWER and payload.status not in {
        ApplicationStatus.UNDER_REVIEW,
        ApplicationStatus.NEEDS_CORRECTION,
    }:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Проверяющий может назначить проверку или запросить доработку.",
        )
    try:
        change_application_status(
            application,
            payload.status,
            actor_id=actor.id,
            comment=payload.comment,
        )
    except InvalidStatusTransition as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    db.commit()
    return {"id": application.id, "status": application.status.value}


@router.patch("/documents/{document_id}/review")
def review_document(
    document_id: int,
    payload: DocumentReviewUpdate,
    actor: User = Depends(require_roles(*REVIEW_ROLES)),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    document = db.get(ApplicantDocument, document_id)
    if document is None:
        raise HTTPException(status_code=404, detail="Документ не найден.")
    old_status = document.status
    document.status = payload.status
    document.review_comment = payload.comment
    document.reviewed_by_id = actor.id
    document.reviewed_at = datetime.now(UTC)
    db.add(
        HistoryEntry(
            applicant_id=document.applicant_id,
            application_id=document.application_id,
            actor_id=actor.id,
            field_name="document_status",
            old_value=old_status.value,
            new_value=payload.status.value,
            comment=payload.comment,
        )
    )
    db.commit()
    return {
        "id": document.id,
        "status": document.status.value,
        "review_comment": document.review_comment,
        "reviewed_at": document.reviewed_at.isoformat(),
    }


@router.get("/documents/{document_id}")
def download_staff_document(
    document_id: int,
    _: User = Depends(require_roles(*STAFF_ROLES)),
    db: Session = Depends(get_db),
):
    document = db.get(ApplicantDocument, document_id)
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


def _import_row_errors(
    db: Session,
    values: dict[str, str],
    row_number: int,
    seen_priorities: set[tuple[int, int]],
) -> list[str]:
    errors: list[str] = []
    email = values.get("email", "").strip().lower()
    if not _EMAIL_PATTERN.fullmatch(email):
        errors.append("Некорректный адрес электронной почты.")
        account = None
    else:
        account = db.scalar(select(User).where(User.email == email))
        if account is None or account.role != UserRole.APPLICANT:
            errors.append("Абитуриент с таким адресом не найден.")

    profile = None
    if account is not None:
        profile = db.scalar(
            select(ApplicantProfile).where(ApplicantProfile.user_id == account.id)
        )
        if profile is None:
            errors.append("Для учётной записи отсутствует карточка абитуриента.")

    if not values.get("last_name", "").strip():
        errors.append("Не указана фамилия.")
    if not values.get("first_name", "").strip():
        errors.append("Не указано имя.")

    specialty = db.scalar(
        select(Specialty).where(
            Specialty.code == values.get("specialty_code", "").strip(),
            Specialty.is_active.is_(True),
        )
    )
    if specialty is None:
        errors.append("Активная специальность с таким кодом не найдена.")

    try:
        study_form = StudyForm(values.get("study_form", "").strip())
    except ValueError:
        study_form = None
        errors.append("Неизвестная форма обучения.")
    try:
        basis = AdmissionBasis(values.get("basis", "").strip())
    except ValueError:
        basis = None
        errors.append("Неизвестная основа обучения.")
    try:
        priority = int(values.get("priority", ""))
        if not 1 <= priority <= 20:
            raise ValueError
    except ValueError:
        priority = None
        errors.append("Приоритет должен быть целым числом от 1 до 20.")

    if specialty is not None and study_form is not None and basis is not None:
        valid_option = db.scalar(
            select(SpecialtyStudyOption.id).where(
                SpecialtyStudyOption.specialty_id == specialty.id,
                SpecialtyStudyOption.study_form == study_form,
            )
        )
        if valid_option is None:
            errors.append("Для специальности недоступна эта форма обучения.")
        valid_plan = db.scalar(
            select(AdmissionPlan.id).where(
                AdmissionPlan.specialty_id == specialty.id,
                AdmissionPlan.study_form == study_form,
                AdmissionPlan.basis == basis,
            )
        )
        if valid_plan is None:
            errors.append("Для выбранной программы нет плана приёма.")

    if profile is not None and priority is not None:
        pair = (profile.id, priority)
        if pair in seen_priorities:
            errors.append("В файле повторяется приоритет абитуриента.")
        elif db.scalar(
            select(Application.id).where(
                Application.applicant_id == profile.id,
                Application.priority == priority,
            )
        ) is not None:
            errors.append("У абитуриента уже есть заявление с таким приоритетом.")
        elif not errors:
            seen_priorities.add(pair)
    return errors


def _apply_import_row(
    db: Session, values: Any, row_number: int, actor_id: int
) -> None:
    email = values["email"].strip().lower()
    account = db.scalar(select(User).where(User.email == email))
    profile = db.scalar(
        select(ApplicantProfile).where(ApplicantProfile.user_id == account.id)
    )
    specialty = db.scalar(
        select(Specialty).where(Specialty.code == values["specialty_code"].strip())
    )
    for field_name in ("last_name", "first_name", "middle_name", "phone"):
        imported_value = values.get(field_name, "").strip()
        if imported_value and getattr(profile, field_name) != imported_value:
            old_value = getattr(profile, field_name)
            setattr(profile, field_name, imported_value)
            db.add(
                HistoryEntry(
                    applicant_id=profile.id,
                    actor_id=actor_id,
                    field_name=field_name,
                    old_value=old_value,
                    new_value=imported_value,
                    comment=f"Импорт, строка {row_number}.",
                )
            )

    application = Application(
        applicant_id=profile.id,
        specialty_id=specialty.id,
        study_form=StudyForm(values["study_form"].strip()),
        basis=AdmissionBasis(values["basis"].strip()),
        priority=int(values["priority"]),
        status=ApplicationStatus.DRAFT,
    )
    db.add(application)
    db.flush()
    db.add(
        HistoryEntry(
            applicant_id=profile.id,
            application_id=application.id,
            actor_id=actor_id,
            field_name="application",
            new_value=f"Импорт, строка {row_number}; специальность {specialty.code}.",
        )
    )


@router.post("/imports/preview", status_code=status.HTTP_201_CREATED)
def import_preview(
    file: UploadFile = File(),
    actor: User = Depends(require_roles(*STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    data = file.file.read(10 * 1024 * 1024 + 1)
    if len(data) > 10 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Файл импорта превышает 10 МБ.")
    db.execute(
        delete(ImportBatch).where(
            ImportBatch.created_at < datetime.now(UTC) - timedelta(hours=24)
        )
    )
    seen_priorities: set[tuple[int, int]] = set()
    try:
        preview = preview_import(
            data,
            file.filename or "",
            required_columns=_IMPORT_COLUMNS,
            validate_row=lambda values, row_number: _import_row_errors(
                db, dict(values), row_number, seen_priorities
            ),
        )
    except ImportFormatError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error

    batch = ImportBatch(
        created_by_id=actor.id,
        valid_rows=[
            {"row_number": row.row_number, "values": row.values}
            for row in preview.valid_rows
        ],
        errors=[
            {"row_number": error.row_number, "message": error.message}
            for error in preview.errors
        ],
    )
    db.add(batch)
    db.commit()
    return {
        "preview_id": batch.id,
        "valid_rows": batch.valid_rows,
        "errors": batch.errors,
        "can_confirm": not batch.errors,
    }


@router.get("/imports/template")
def download_import_template(
    _: User = Depends(require_roles(*STAFF_ROLES)),
) -> StreamingResponse:
    content = export_csv([], _IMPORT_COLUMNS)
    return StreamingResponse(
        io.BytesIO(content),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="applicants-template.csv"'},
    )


@router.post("/imports/{preview_id}/confirm")
def confirm_import_preview(
    preview_id: int,
    actor: User = Depends(require_roles(*STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> dict[str, int]:
    batch = db.scalar(
        select(ImportBatch).where(
            ImportBatch.id == preview_id,
            ImportBatch.created_by_id == actor.id,
        )
    )
    if batch is None:
        raise HTTPException(status_code=404, detail="Предпросмотр импорта не найден.")
    if batch.confirmed_at is not None:
        raise HTTPException(status_code=409, detail="Этот импорт уже подтверждён.")
    created_at = batch.created_at
    if created_at.tzinfo is None:
        created_at = created_at.replace(tzinfo=UTC)
    if datetime.now(UTC) - created_at > timedelta(hours=24):
        raise HTTPException(status_code=410, detail="Срок предпросмотра истёк.")

    rows = tuple(
        ImportRow(row_number=item["row_number"], values=item["values"])
        for item in batch.valid_rows
    )
    errors = tuple(
        ImportRowError(row_number=item["row_number"], message=item["message"])
        for item in batch.errors
    )
    preview = ImportPreview(valid_rows=rows, errors=errors)
    if preview.errors:
        raise HTTPException(
            status_code=422,
            detail={
                "message": str(ImportConfirmationError("Исправьте ошибки предпросмотра.")),
                "errors": batch.errors,
            },
        )

    seen_priorities: set[tuple[int, int]] = set()
    for row in rows:
        errors_for_row = _import_row_errors(
            db, row.values, row.row_number, seen_priorities
        )
        if errors_for_row:
            raise HTTPException(
                status_code=409,
                detail={"row": row.row_number, "errors": errors_for_row},
            )
    try:
        imported_count = confirm_import(
            db,
            preview,
            lambda session, values, row_number: _apply_import_row(
                session, values, row_number, actor.id
            ),
        )
        batch.confirmed_at = datetime.now(UTC)
        batch.valid_rows = []
        batch.errors = []
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Данные изменились после предпросмотра. Создайте новый импорт.",
        ) from error
    except ImportConfirmationError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    return {"imported": imported_count}


@router.get("/rating/{specialty_id}")
def specialty_rating(
    specialty_id: int,
    study_form: StudyForm,
    basis: AdmissionBasis,
    _: User = Depends(require_roles(*LEADERSHIP_ROLES)),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    plan = db.scalar(
        select(AdmissionPlan).where(
            AdmissionPlan.specialty_id == specialty_id,
            AdmissionPlan.study_form == study_form,
            AdmissionPlan.basis == basis,
        )
    )
    if plan is None:
        raise HTTPException(status_code=404, detail="План приёма не найден.")
    applications = db.scalars(
        select(Application)
        .options(
            selectinload(Application.applicant).selectinload(
                ApplicantProfile.exam_scores
            )
        )
        .where(
            Application.specialty_id == specialty_id,
            Application.study_form == study_form,
            Application.basis == basis,
        )
    ).all()
    ranking = calculate_ranking(applications, plan.seats)
    return {
        "specialty_id": specialty_id,
        "study_form": study_form.value,
        "basis": basis.value,
        "seats": plan.seats,
        "applicants": [
            {
                "application_id": row.application_id,
                "applicant_id": row.applicant_id,
                "full_name": row.full_name,
                "exam_points": row.exam_points,
                "achievement_points": row.achievement_points,
                "total_points": row.total_points,
                "rank": row.rank,
                "within_plan": row.within_plan,
                "free_seats": row.free_seats,
            }
            for row in ranking
        ],
    }


@router.get("/specialties")
def staff_specialty_catalog(
    _: User = Depends(require_roles(*STAFF_ROLES)),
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


@router.get("/export")
def export_applicants(
    format: Literal["csv", "xlsx"] = "xlsx",
    q: str | None = None,
    phone: str | None = None,
    min_score: int | None = Query(default=None, ge=0),
    max_score: int | None = Query(default=None, ge=0),
    specialty_id: int | None = Query(default=None, gt=0),
    application_status: ApplicationStatus | None = None,
    study_form: StudyForm | None = None,
    has_benefit: bool | None = None,
    sort_by: Literal["score", "name", "submitted_at"] = "score",
    sort_order: Literal["asc", "desc"] = "desc",
    _: User = Depends(require_roles(*LEADERSHIP_ROLES)),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    if min_score is not None and max_score is not None and min_score > max_score:
        raise HTTPException(status_code=422, detail="Некорректный диапазон баллов.")
    statement, _ = _list_statement(
        q=q,
        phone=phone,
        min_score=min_score,
        max_score=max_score,
        specialty_id=specialty_id,
        application_status=application_status,
        study_form=study_form,
        has_benefit=has_benefit,
        sort_by=sort_by,
        sort_order=sort_order,
    )
    result_rows = db.execute(statement).all()
    export_rows = [
        {
            "ID заявления": application.id,
            "ID абитуриента": profile.id,
            "Фамилия": profile.last_name or "",
            "Имя": profile.first_name or "",
            "Отчество": profile.middle_name or "",
            "Электронная почта": email,
            "Телефон": profile.phone or "",
            "Код специальности": specialty.code if specialty else "",
            "Специальность": specialty.name if specialty else "",
            "Форма обучения": application.study_form.value if application else "",
            "Основа": application.basis.value if application else "",
            "Приоритет": application.priority if application else "",
            "Статус": application.status.value if application else "Карточка без заявления",
            "Сумма баллов": int(total_points),
            "Дата подачи": application.submitted_at.isoformat()
            if application and application.submitted_at
            else "",
        }
        for application, profile, email, specialty, total_points in result_rows
    ]
    headers = [
        "ID заявления",
        "ID абитуриента",
        "Фамилия",
        "Имя",
        "Отчество",
        "Электронная почта",
        "Телефон",
        "Код специальности",
        "Специальность",
        "Форма обучения",
        "Основа",
        "Приоритет",
        "Статус",
        "Сумма баллов",
        "Дата подачи",
    ]
    if format == "csv":
        content = export_csv(export_rows, headers)
        media_type = "text/csv; charset=utf-8"
        filename = "applicants.csv"
    else:
        content = export_xlsx(export_rows, headers)
        media_type = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        filename = "applicants.xlsx"
    return StreamingResponse(
        io.BytesIO(content),
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
