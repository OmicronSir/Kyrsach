from sqlalchemy import func, select

from app.models.entities import ApplicantProfile, Application, Specialty, User
from app.models.enums import UserRole
from seed import seed_demo_data


def test_seed_is_idempotent_and_creates_thirty_applicants(db_session_factory):
    first = seed_demo_data(db_session_factory, password="SeedTestPassphrase2026")
    second = seed_demo_data(db_session_factory, password="SeedTestPassphrase2026")

    assert first["applicants"] == 30
    assert first["specialties"] == 4
    assert second == first
    with db_session_factory() as db:
        applicants = db.scalar(
            select(func.count(User.id)).where(User.email.like("applicant%@example.test"))
        )
        profiles = db.scalar(select(func.count(ApplicantProfile.id)))
        applications = db.scalar(select(func.count(Application.id)))
        admin = db.scalar(select(User).where(User.email == "admin@example.test"))
        specialties = db.scalar(select(func.count(Specialty.id)))
        assert applicants == 30
        assert profiles == 30
        assert applications == first["applications"]
        assert admin is not None and admin.role == UserRole.ADMIN
        assert specialties == 4
