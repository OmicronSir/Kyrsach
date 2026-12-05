from sqlalchemy import func, select

from app.models.entities import (
    AdmissionPlan,
    ApplicantDocument,
    ApplicantProfile,
    Application,
    Specialty,
    SpecialtyStudyOption,
    User,
)
from app.models.enums import AdmissionBasis, StudyForm, UserRole
from app.security import hash_password


def _add_user(db_session_factory, email: str, role: UserRole) -> int:
    with db_session_factory() as db:
        user = User(
            email=email,
            password_hash=hash_password("WorkflowPassphrase2026"),
            role=role,
        )
        db.add(user)
        db.flush()
        if role == UserRole.APPLICANT:
            db.add(ApplicantProfile(user_id=user.id, contact_email=email))
        db.commit()
        return user.id


def test_registration_hashes_password_and_session_enforces_roles(client, db_session_factory):
    response = client.post(
        "/auth/register",
        data={"email": "new@example.test", "password": "RegistrationPass2026"},
        follow_redirects=False,
    )

    assert response.status_code == 303
    assert client.get("/auth/me").json()["role"] == "applicant"
    assert client.get("/staff/applicants").status_code == 403
    with db_session_factory() as db:
        user = db.scalar(select(User).where(User.email == "new@example.test"))
        assert user is not None
        assert user.password_hash != "RegistrationPass2026"


def test_staff_search_includes_cards_without_applications(client, db_session_factory):
    _add_user(db_session_factory, "secretary@example.test", UserRole.SECRETARY)
    _add_user(db_session_factory, "with-app@example.test", UserRole.APPLICANT)
    _add_user(db_session_factory, "without-app@example.test", UserRole.APPLICANT)
    with db_session_factory() as db:
        profile = db.scalar(
            select(ApplicantProfile)
            .join(User)
            .where(User.email == "with-app@example.test")
        )
        specialty = Specialty(code="09.01.01", name="Системы")
        db.add(specialty)
        db.flush()
        db.add(
            Application(
                applicant_id=profile.id,
                specialty_id=specialty.id,
                study_form=StudyForm.FULL_TIME,
                basis=AdmissionBasis.BUDGET,
                priority=1,
            )
        )
        db.commit()

    client.post(
        "/auth/login",
        data={"email": "secretary@example.test", "password": "WorkflowPassphrase2026"},
        follow_redirects=False,
    )
    response = client.get("/staff/applicants")

    assert response.status_code == 200
    assert response.json()["total"] == 2
    assert {item["status"] for item in response.json()["items"]} == {
        "draft",
        "no_application",
    }
    submitted = client.get(
        "/staff/applicants", params={"application_status": "submitted"}
    )
    assert submitted.json()["total"] == 0


def test_applicant_document_download_is_owner_only(client, db_session_factory, monkeypatch, tmp_path):
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path))
    first_id = _add_user(db_session_factory, "first@example.test", UserRole.APPLICANT)
    second_id = _add_user(db_session_factory, "second@example.test", UserRole.APPLICANT)
    client.post(
        "/auth/login",
        data={"email": "first@example.test", "password": "WorkflowPassphrase2026"},
        follow_redirects=False,
    )
    upload = client.post(
        "/applicant/documents",
        data={"document_type": "Паспорт"},
        files={"file": ("passport.pdf", b"%PDF-1.4\ntest", "application/pdf")},
    )
    assert upload.status_code == 201, upload.text
    document_id = upload.json()["id"]
    assert client.get(f"/applicant/documents/{document_id}").content.startswith(b"%PDF-")
    assert client.post("/auth/logout", follow_redirects=False).status_code == 303
    client.post(
        "/auth/login",
        data={"email": "second@example.test", "password": "WorkflowPassphrase2026"},
        follow_redirects=False,
    )
    assert client.get(f"/applicant/documents/{document_id}").status_code == 404
    rejected = client.post(
        "/applicant/documents",
        data={"document_type": "Файл"},
        files={"file": ("not-allowed.txt", b"text", "text/plain")},
    )
    assert rejected.status_code == 415
    assert first_id != second_id


def test_staff_import_writes_only_after_confirm(client, db_session_factory):
    _add_user(db_session_factory, "secretary@example.test", UserRole.SECRETARY)
    _add_user(db_session_factory, "candidate@example.test", UserRole.APPLICANT)
    with db_session_factory() as db:
        specialty = Specialty(code="09.02.01", name="Программирование")
        db.add(specialty)
        db.flush()
        db.add(
            SpecialtyStudyOption(
                specialty_id=specialty.id,
                study_form=StudyForm.FULL_TIME,
            )
        )
        db.add(
            AdmissionPlan(
                specialty_id=specialty.id,
                study_form=StudyForm.FULL_TIME,
                basis=AdmissionBasis.BUDGET,
                seats=25,
            )
        )
        db.commit()

    client.post(
        "/auth/login",
        data={"email": "secretary@example.test", "password": "WorkflowPassphrase2026"},
        follow_redirects=False,
    )
    csv_data = (
        "email,last_name,first_name,specialty_code,study_form,basis,priority\n"
        "candidate@example.test,Петров,Анна,09.02.01,full_time,budget,1\n"
    ).encode("utf-8")
    preview = client.post(
        "/staff/imports/preview",
        files={"file": ("candidates.csv", csv_data, "text/csv")},
    )
    assert preview.status_code == 201 and preview.json()["can_confirm"]
    with db_session_factory() as db:
        assert db.scalar(select(func.count(Application.id))) == 0

    confirmed = client.post(
        f"/staff/imports/{preview.json()['preview_id']}/confirm"
    )

    assert confirmed.status_code == 200
    assert confirmed.json()["imported"] == 1
    assert client.post(
        f"/staff/imports/{preview.json()['preview_id']}/confirm"
    ).status_code == 409
    with db_session_factory() as db:
        assert db.scalar(select(func.count(Application.id))) == 1
