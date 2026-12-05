from sqlalchemy import select

from app.models.entities import ApplicantProfile, HistoryEntry, User
from app.models.enums import UserRole


def test_applicant_profile_update_validates_snils_and_records_history(client, db_session_factory):
    client.post(
        "/auth/register",
        data={"email": "applicant@example.test", "password": "ApplicantPassphrase2026"},
        follow_redirects=False,
    )
    updated = client.patch(
        "/applicant/profile",
        json={"last_name": "Иванов", "snils": "112-233-445 95"},
    )
    assert updated.status_code == 200
    assert updated.json()["snils"] == "112-233-445 95"
    invalid = client.patch(
        "/applicant/profile", json={"snils": "112-233-445 00"}
    )
    assert invalid.status_code == 422

    with db_session_factory() as db:
        applicant = db.scalar(select(User).where(User.email == "applicant@example.test"))
        profile = db.scalar(
            select(ApplicantProfile).where(ApplicantProfile.user_id == applicant.id)
        )
        entries = db.scalars(
            select(HistoryEntry).where(HistoryEntry.applicant_id == profile.id)
        ).all()
        assert {entry.field_name for entry in entries} == {"last_name", "snils"}
        assert applicant.role == UserRole.APPLICANT
