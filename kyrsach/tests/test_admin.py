from sqlalchemy import select

from app.models.entities import AdmissionPlan, ApplicantProfile, Specialty, User
from app.models.enums import AdmissionBasis, StudyForm, UserRole
from app.security import hash_password


def test_admin_manages_users_specialties_and_plans(client, db_session_factory):
    with db_session_factory() as db:
        admin = User(
            email="admin@example.test",
            password_hash=hash_password("AdminPassphrase2026"),
            role=UserRole.ADMIN,
        )
        db.add(admin)
        db.commit()
        admin_id = admin.id
    client.post(
        "/auth/login",
        data={"email": "admin@example.test", "password": "AdminPassphrase2026"},
        follow_redirects=False,
    )

    created_user = client.post(
        "/admin/users",
        json={
            "email": "reviewer@example.test",
            "password": "ReviewerPassphrase2026",
            "role": "reviewer",
        },
    )
    assert created_user.status_code == 201
    assert "password_hash" not in created_user.json()

    created_specialty = client.post(
        "/admin/specialties",
        json={
            "code": "09.03.99",
            "name": "Тестовая программа",
            "study_forms": ["full_time", "part_time"],
        },
    )
    assert created_specialty.status_code == 201
    specialty_id = created_specialty.json()["id"]
    plan = client.post(
        "/admin/plans",
        json={
            "specialty_id": specialty_id,
            "study_form": "full_time",
            "basis": "budget",
            "seats": 30,
        },
    )
    assert plan.status_code == 201
    plan_id = plan.json()["id"]
    assert client.patch(f"/admin/plans/{plan_id}", json={"seats": 32}).json()["seats"] == 32
    assert client.put(
        f"/admin/specialties/{specialty_id}/forms",
        json={"study_forms": ["part_time"]},
    ).status_code == 409
    assert client.patch(
        f"/admin/users/{admin_id}/role", json={"role": "manager"}
    ).status_code == 409

    with db_session_factory() as db:
        user = db.scalar(select(User).where(User.email == "reviewer@example.test"))
        assert user is not None and user.password_hash != "ReviewerPassphrase2026"
        assert db.scalar(
            select(ApplicantProfile.id).where(ApplicantProfile.user_id == user.id)
        ) is None
        saved_plan = db.get(AdmissionPlan, plan_id)
        assert saved_plan is not None and saved_plan.seats == 32
        specialty = db.get(Specialty, specialty_id)
        assert specialty is not None


def test_non_admin_cannot_manage_admin_routes(client, db_session_factory):
    with db_session_factory() as db:
        applicant = User(
            email="applicant@example.test",
            password_hash=hash_password("ApplicantPassphrase2026"),
            role=UserRole.APPLICANT,
        )
        db.add(applicant)
        db.flush()
        db.add(ApplicantProfile(user_id=applicant.id))
        db.commit()
    client.post(
        "/auth/login",
        data={"email": "applicant@example.test", "password": "ApplicantPassphrase2026"},
        follow_redirects=False,
    )
    assert client.get("/admin/users").status_code == 403
    assert client.get("/admin").status_code == 403
