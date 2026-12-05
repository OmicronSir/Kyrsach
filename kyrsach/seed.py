import os
import random
from datetime import UTC, date, datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import sessionmaker

from app.database import SessionLocal, create_tables
from app.models.entities import (
    AdmissionPlan,
    ApplicantBenefit,
    ApplicantProfile,
    Application,
    ExamScore,
    HistoryEntry,
    Specialty,
    SpecialtyStudyOption,
    User,
)
from app.models.enums import (
    AdmissionBasis,
    ApplicationStatus,
    StudyForm,
    UserRole,
)
from app.security import hash_password

DEMO_PASSWORD = os.getenv("SEED_DEMO_PASSWORD", "DemoPass2026!")
_SPECIALTY_DATA = (
    ("09.03.01", "Информатика и вычислительная техника", (StudyForm.FULL_TIME, StudyForm.PART_TIME, StudyForm.DISTANCE)),
    ("09.03.02", "Информационные системы и технологии", (StudyForm.FULL_TIME, StudyForm.PART_TIME)),
    ("38.03.01", "Экономика", (StudyForm.FULL_TIME, StudyForm.DISTANCE)),
    ("40.03.01", "Юриспруденция", (StudyForm.FULL_TIME,)),
)
_ROLE_ACCOUNTS = (
    ("admin@example.test", UserRole.ADMIN),
    ("secretary@example.test", UserRole.SECRETARY),
    ("reviewer@example.test", UserRole.REVIEWER),
    ("manager@example.test", UserRole.MANAGER),
)
_LAST_NAMES = (
    "Андреев", "Белов", "Васильев", "Гаврилов", "Данилов", "Егоров",
    "Жуков", "Захаров", "Иванов", "Кузнецов", "Лебедев", "Макаров",
    "Никитин", "Орлов", "Павлов", "Романов", "Семёнов", "Тихонов",
    "Уваров", "Фёдоров", "Харитонов", "Цветков", "Чернов", "Ширяев",
    "Щербаков", "Юдин", "Яковлев", "Абрамов", "Борисов", "Волков",
)
_FIRST_NAMES = (
    "Александр", "Анна", "Артём", "Виктория", "Даниил", "Екатерина",
    "Иван", "Мария", "Михаил", "Полина", "Роман", "София",
)
_MIDDLE_NAMES = (
    "Алексеевич", "Андреевна", "Владимирович", "Дмитриевна",
    "Иванович", "Игоревна", "Максимович", "Михайловна",
)
_SUBJECTS = ("Математика", "Русский язык", "Информатика", "Обществознание")
_STATUS_CYCLE = (
    ApplicationStatus.DRAFT,
    ApplicationStatus.SUBMITTED,
    ApplicationStatus.UNDER_REVIEW,
    ApplicationStatus.NEEDS_CORRECTION,
    ApplicationStatus.RESERVE,
    ApplicationStatus.ENROLLED,
    ApplicationStatus.REJECTED,
    ApplicationStatus.WITHDRAWN,
)


def _get_or_create_user(
    db,
    email: str,
    role: UserRole,
    password: str,
) -> User:
    user = db.scalar(select(User).where(User.email == email))
    if user is None:
        user = User(email=email, password_hash=hash_password(password), role=role)
        db.add(user)
        db.flush()
    return user


def seed_demo_data(
    session_factory: sessionmaker[Any] = SessionLocal,
    password: str = DEMO_PASSWORD,
) -> dict[str, int]:
    randomizer = random.Random(2026)

    with session_factory() as db:
        staff_users = {
            role: _get_or_create_user(db, email, role, password)
            for email, role in _ROLE_ACCOUNTS
        }

        specialties: list[Specialty] = []
        forms_by_specialty: dict[int, tuple[StudyForm, ...]] = {}
        for code, name, study_forms in _SPECIALTY_DATA:
            specialty = db.scalar(select(Specialty).where(Specialty.code == code))
            if specialty is None:
                specialty = Specialty(code=code, name=name)
                db.add(specialty)
                db.flush()
            else:
                specialty.name = name
                specialty.is_active = True
            existing_forms = {option.study_form for option in specialty.study_options}
            for study_form in study_forms:
                if study_form not in existing_forms:
                    db.add(
                        SpecialtyStudyOption(
                            specialty_id=specialty.id,
                            study_form=study_form,
                        )
                    )
                for basis in AdmissionBasis:
                    plan = db.scalar(
                        select(AdmissionPlan).where(
                            AdmissionPlan.specialty_id == specialty.id,
                            AdmissionPlan.study_form == study_form,
                            AdmissionPlan.basis == basis,
                        )
                    )
                    if plan is None:
                        db.add(
                            AdmissionPlan(
                                specialty_id=specialty.id,
                                study_form=study_form,
                                basis=basis,
                                seats=20 if basis == AdmissionBasis.BUDGET else 35,
                            )
                        )
            specialties.append(specialty)
            forms_by_specialty[specialty.id] = study_forms
        db.flush()

        profile_ids: list[int] = []
        for index in range(30):
            email = f"applicant{index + 1:02d}@example.test"
            user = _get_or_create_user(db, email, UserRole.APPLICANT, password)
            user.role = UserRole.APPLICANT
            user.is_active = True
            profile = db.scalar(
                select(ApplicantProfile).where(ApplicantProfile.user_id == user.id)
            )
            if profile is None:
                birth_date = date(2005, 1, 1) + timedelta(days=index * 41)
                profile = ApplicantProfile(
                    user_id=user.id,
                    last_name=_LAST_NAMES[index],
                    first_name=_FIRST_NAMES[index % len(_FIRST_NAMES)],
                    middle_name=_MIDDLE_NAMES[index % len(_MIDDLE_NAMES)],
                    birth_date=birth_date,
                    birth_place=f"г. Учебный, регион {index % 8 + 1}",
                    gender="Женский" if index % 2 else "Мужской",
                    citizenship="Российская Федерация",
                    passport_series=f"90{index % 100:02d}",
                    passport_number=f"{100000 + index:06d}",
                    passport_issued_by="Тестовое подразделение МВД",
                    passport_issue_date=date(2021, 6, 1) + timedelta(days=index),
                    passport_department_code="000-000",
                    phone=f"+7999000{index + 1:04d}",
                    contact_email=email,
                    registration_address=f"г. Учебный, ул. Демонстрационная, д. {index + 1}",
                    residential_address=f"г. Учебный, ул. Учебная, д. {index + 1}",
                    education_document="Аттестат о среднем общем образовании",
                    educational_institution=f"Учебный лицей № {index % 12 + 1}",
                    graduation_year=2023 + index % 4,
                    individual_achievement_points=index % 11,
                )
                db.add(profile)
                db.flush()

            profile_ids.append(profile.id)
            existing_scores = db.scalar(
                select(func.count(ExamScore.id)).where(ExamScore.applicant_id == profile.id)
            )
            if not existing_scores:
                for subject in _SUBJECTS[:3]:
                    db.add(
                        ExamScore(
                            applicant_id=profile.id,
                            subject=subject,
                            score=randomizer.randint(55, 100),
                        )
                    )

            existing_benefit = db.scalar(
                select(ApplicantBenefit.id)
                .where(ApplicantBenefit.applicant_id == profile.id)
                .limit(1)
            )
            if index % 4 == 0 and existing_benefit is None:
                db.add(
                    ApplicantBenefit(
                        applicant_id=profile.id,
                        category="Олимпиада",
                        details="Синтетические данные для демонстрации.",
                    )
                )

            existing_applications = db.scalar(
                select(func.count(Application.id)).where(
                    Application.applicant_id == profile.id
                )
            )
            if existing_applications:
                continue

            application_count = 1 + index % 3
            for priority in range(1, application_count + 1):
                specialty = specialties[(index + priority - 1) % len(specialties)]
                available_forms = forms_by_specialty[specialty.id]
                study_form = available_forms[(index + priority - 1) % len(available_forms)]
                basis = (
                    AdmissionBasis.BUDGET
                    if (index + priority) % 2 == 0
                    else AdmissionBasis.PAID
                )
                status_value = _STATUS_CYCLE[(index + priority - 1) % len(_STATUS_CYCLE)]
                submitted_at = (
                    None
                    if status_value == ApplicationStatus.DRAFT
                    else datetime.now(UTC) - timedelta(days=index + priority)
                )
                application = Application(
                    applicant_id=profile.id,
                    specialty_id=specialty.id,
                    study_form=study_form,
                    basis=basis,
                    priority=priority,
                    status=status_value,
                    submitted_at=submitted_at,
                )
                db.add(application)
                db.flush()
                db.add(
                    HistoryEntry(
                        applicant_id=profile.id,
                        application_id=application.id,
                        actor_id=staff_users[UserRole.SECRETARY].id,
                        field_name="status",
                        old_value=None,
                        new_value=status_value.value,
                        comment="Начальный статус синтетической записи.",
                    )
                )

        db.commit()
        application_count = db.scalar(
            select(func.count(Application.id)).where(
                Application.applicant_id.in_(profile_ids)
            )
        ) or 0
        return {
            "applicants": len(profile_ids),
            "specialties": len(specialties),
            "applications": application_count,
        }


def main() -> None:
    create_tables()
    summary = seed_demo_data()
    print(
        "Демо-данные готовы: "
        f"{summary['applicants']} абитуриентов, "
        f"{summary['specialties']} специальности, "
        f"{summary['applications']} заявления."
    )
    print("Пароль тестовых учётных записей задан переменной SEED_DEMO_PASSWORD.")


if __name__ == "__main__":
    main()
