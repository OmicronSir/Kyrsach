from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.database import get_db
from app.dependencies import require_roles
from app.models.entities import (
    AdmissionPlan,
    ApplicantProfile,
    Application,
    Specialty,
    SpecialtyStudyOption,
    User,
)
from app.models.enums import UserRole
from app.schemas.admin import (
    AdminUserActiveUpdate,
    AdminUserCreate,
    AdminUserRoleUpdate,
    AdmissionPlanCreate,
    AdmissionPlanUpdate,
    SpecialtyCreate,
    SpecialtyFormsUpdate,
    SpecialtyUpdate,
)
from app.security import hash_password

router = APIRouter(prefix="/admin", tags=["Администрирование"])


def _get_user(db: Session, user_id: int) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="Пользователь не найден.")
    return user


def _user_data(user: User) -> dict[str, Any]:
    return {
        "id": user.id,
        "email": user.email,
        "role": user.role.value,
        "is_active": user.is_active,
        "created_at": user.created_at.isoformat(),
    }


def _specialty_data(specialty: Specialty) -> dict[str, Any]:
    return {
        "id": specialty.id,
        "code": specialty.code,
        "name": specialty.name,
        "is_active": specialty.is_active,
        "study_forms": sorted(option.study_form.value for option in specialty.study_options),
    }


def _ensure_another_active_admin(db: Session, user: User) -> None:
    active_admins = db.scalar(
        select(func.count(User.id)).where(
            User.role == UserRole.ADMIN,
            User.is_active.is_(True),
        )
    ) or 0
    if active_admins <= 1:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Нельзя отключить или понизить роль последнего активного администратора.",
        )


@router.get("/users")
def list_users(
    q: str | None = None,
    role: UserRole | None = None,
    is_active: bool | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=100),
    _: User = Depends(require_roles(UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    statement = select(User)
    if q and q.strip():
        statement = statement.where(User.email.ilike(f"%{q.strip()}%"))
    if role is not None:
        statement = statement.where(User.role == role)
    if is_active is not None:
        statement = statement.where(User.is_active.is_(is_active))
    total = db.scalar(
        select(func.count()).select_from(statement.order_by(None).subquery())
    ) or 0
    users = db.scalars(
        statement.order_by(User.email).offset((page - 1) * page_size).limit(page_size)
    ).all()
    return {
        "items": [_user_data(user) for user in users],
        "page": page,
        "page_size": page_size,
        "total": total,
        "pages": (total + page_size - 1) // page_size,
    }


@router.post("/users", status_code=status.HTTP_201_CREATED)
def create_user(
    payload: AdminUserCreate,
    actor: User = Depends(require_roles(UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    user = User(
        email=payload.email,
        password_hash=hash_password(payload.password),
        role=payload.role,
    )
    db.add(user)
    try:
        db.flush()
        if payload.role == UserRole.APPLICANT:
            db.add(ApplicantProfile(user_id=user.id, contact_email=user.email))
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Пользователь с таким адресом уже существует.",
        ) from error
    db.refresh(user)
    return _user_data(user)


@router.patch("/users/{user_id}/role")
def update_user_role(
    user_id: int,
    payload: AdminUserRoleUpdate,
    _: User = Depends(require_roles(UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    user = _get_user(db, user_id)
    if user.role == UserRole.ADMIN and user.is_active and payload.role != UserRole.ADMIN:
        _ensure_another_active_admin(db, user)
    user.role = payload.role
    if payload.role == UserRole.APPLICANT and user.applicant_profile is None:
        db.add(ApplicantProfile(user_id=user.id, contact_email=user.email))
    db.commit()
    db.refresh(user)
    return _user_data(user)


@router.patch("/users/{user_id}/active")
def update_user_active(
    user_id: int,
    payload: AdminUserActiveUpdate,
    actor: User = Depends(require_roles(UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    user = _get_user(db, user_id)
    if user.id == actor.id and not payload.is_active:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Нельзя отключить собственную учётную запись.",
        )
    if user.role == UserRole.ADMIN and user.is_active and not payload.is_active:
        _ensure_another_active_admin(db, user)
    user.is_active = payload.is_active
    db.commit()
    db.refresh(user)
    return _user_data(user)


@router.get("/specialties")
def list_specialties(
    _: User = Depends(require_roles(UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    specialties = db.scalars(
        select(Specialty)
        .options(selectinload(Specialty.study_options))
        .order_by(Specialty.code)
    ).all()
    return [_specialty_data(specialty) for specialty in specialties]


@router.post("/specialties", status_code=status.HTTP_201_CREATED)
def create_specialty(
    payload: SpecialtyCreate,
    _: User = Depends(require_roles(UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    specialty = Specialty(code=payload.code, name=payload.name)
    specialty.study_options = [
        SpecialtyStudyOption(study_form=study_form)
        for study_form in payload.study_forms
    ]
    db.add(specialty)
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Специальность с таким кодом уже существует.",
        ) from error
    db.refresh(specialty)
    return _specialty_data(specialty)


@router.patch("/specialties/{specialty_id}")
def update_specialty(
    specialty_id: int,
    payload: SpecialtyUpdate,
    _: User = Depends(require_roles(UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    specialty = db.get(Specialty, specialty_id)
    if specialty is None:
        raise HTTPException(status_code=404, detail="Специальность не найдена.")
    for field_name, value in payload.model_dump(exclude_unset=True).items():
        setattr(specialty, field_name, value)
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Код специальности уже используется.",
        ) from error
    db.refresh(specialty)
    return _specialty_data(specialty)


@router.put("/specialties/{specialty_id}/forms")
def update_specialty_forms(
    specialty_id: int,
    payload: SpecialtyFormsUpdate,
    _: User = Depends(require_roles(UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    specialty = db.scalar(
        select(Specialty)
        .options(selectinload(Specialty.study_options))
        .where(Specialty.id == specialty_id)
    )
    if specialty is None:
        raise HTTPException(status_code=404, detail="Специальность не найдена.")

    requested_forms = set(payload.study_forms)
    existing_options = {option.study_form: option for option in specialty.study_options}
    removed_forms = set(existing_options) - requested_forms
    for study_form in removed_forms:
        has_applications = db.scalar(
            select(Application.id).where(
                Application.specialty_id == specialty_id,
                Application.study_form == study_form,
            ).limit(1)
        )
        has_plans = db.scalar(
            select(AdmissionPlan.id).where(
                AdmissionPlan.specialty_id == specialty_id,
                AdmissionPlan.study_form == study_form,
            ).limit(1)
        )
        if has_applications or has_plans:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Нельзя удалить форму обучения, связанную с заявлениями или планом приёма.",
            )
        db.delete(existing_options[study_form])

    for study_form in requested_forms - set(existing_options):
        db.add(SpecialtyStudyOption(specialty_id=specialty_id, study_form=study_form))
    db.commit()
    db.refresh(specialty)
    return _specialty_data(specialty)


@router.get("/plans")
def list_plans(
    specialty_id: int | None = Query(default=None, gt=0),
    _: User = Depends(require_roles(UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    statement = select(AdmissionPlan).options(selectinload(AdmissionPlan.specialty))
    if specialty_id is not None:
        statement = statement.where(AdmissionPlan.specialty_id == specialty_id)
    plans = db.scalars(
        statement.order_by(AdmissionPlan.specialty_id, AdmissionPlan.study_form, AdmissionPlan.basis)
    ).all()
    return [
        {
            "id": plan.id,
            "specialty_id": plan.specialty_id,
            "specialty_code": plan.specialty.code,
            "specialty_name": plan.specialty.name,
            "study_form": plan.study_form.value,
            "basis": plan.basis.value,
            "seats": plan.seats,
        }
        for plan in plans
    ]


@router.post("/plans", status_code=status.HTTP_201_CREATED)
def create_plan(
    payload: AdmissionPlanCreate,
    _: User = Depends(require_roles(UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    specialty = db.get(Specialty, payload.specialty_id)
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
            status_code=422,
            detail="У специальности нет такой формы обучения.",
        )
    plan = AdmissionPlan(**payload.model_dump())
    db.add(plan)
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="План для этих специальности, формы и основы уже существует.",
        ) from error
    db.refresh(plan)
    return {
        "id": plan.id,
        "specialty_id": plan.specialty_id,
        "study_form": plan.study_form.value,
        "basis": plan.basis.value,
        "seats": plan.seats,
    }


@router.patch("/plans/{plan_id}")
def update_plan(
    plan_id: int,
    payload: AdmissionPlanUpdate,
    _: User = Depends(require_roles(UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    plan = db.get(AdmissionPlan, plan_id)
    if plan is None:
        raise HTTPException(status_code=404, detail="План приёма не найден.")
    plan.seats = payload.seats
    db.commit()
    return {"id": plan.id, "seats": plan.seats}


@router.delete("/plans/{plan_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_plan(
    plan_id: int,
    _: User = Depends(require_roles(UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> None:
    plan = db.get(AdmissionPlan, plan_id)
    if plan is None:
        raise HTTPException(status_code=404, detail="План приёма не найден.")
    db.delete(plan)
    db.commit()
