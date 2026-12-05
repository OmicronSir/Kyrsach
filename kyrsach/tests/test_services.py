import csv
import io
from types import SimpleNamespace

import pytest

from app.models.enums import ApplicationStatus, UserRole
from app.schemas.applicant import ApplicantProfileUpdate
from app.services.exporting import export_csv
from app.services.importing import (
    ImportConfirmationError,
    confirm_import,
    preview_import,
)
from app.services.ranking import calculate_ranking
from app.services.statuses import InvalidStatusTransition, change_application_status
from app.models.entities import User


def test_status_transition_records_history_and_rejects_invalid_transition():
    application = SimpleNamespace(
        id=12,
        applicant_id=4,
        status=ApplicationStatus.DRAFT,
        submitted_at=None,
        history_entries=[],
    )

    entry = change_application_status(
        application,
        ApplicationStatus.SUBMITTED,
        actor_id=7,
        comment="Подано",
    )

    assert application.status == ApplicationStatus.SUBMITTED
    assert application.submitted_at is not None
    assert entry.old_value == "draft"
    assert entry.new_value == "submitted"
    assert entry.comment == "Подано"
    assert application.history_entries == [entry]
    with pytest.raises(InvalidStatusTransition, match="Нельзя изменить статус"):
        change_application_status(
            application,
            ApplicationStatus.ENROLLED,
            actor_id=7,
            comment="Нельзя пропустить проверку",
        )


def test_ranking_sums_scores_filters_drafts_and_respects_capacity():
    first = SimpleNamespace(
        id=1,
        applicant_id=10,
        status=ApplicationStatus.SUBMITTED,
        applicant=SimpleNamespace(
            last_name="Петров",
            first_name="Анна",
            middle_name=None,
            exam_scores=[SimpleNamespace(score=90), SimpleNamespace(score=85)],
            individual_achievement_points=5,
        ),
    )
    second = SimpleNamespace(
        id=2,
        applicant_id=11,
        status=ApplicationStatus.UNDER_REVIEW,
        applicant=SimpleNamespace(
            last_name="Иванов",
            first_name="Пётр",
            middle_name=None,
            exam_scores=[SimpleNamespace(score=95), SimpleNamespace(score=90)],
            individual_achievement_points=0,
        ),
    )
    draft = SimpleNamespace(
        id=3,
        applicant_id=12,
        status=ApplicationStatus.DRAFT,
        applicant=SimpleNamespace(
            last_name="Сидоров",
            first_name="Илья",
            middle_name=None,
            exam_scores=[SimpleNamespace(score=100)],
            individual_achievement_points=10,
        ),
    )

    result = calculate_ranking([first, draft, second], seats=1)

    assert [item.application_id for item in result] == [2, 1]
    assert result[0].total_points == 185
    assert result[0].within_plan is True
    assert result[0].free_seats == 0
    assert result[1].total_points == 180
    assert result[1].within_plan is False
    assert result[1].free_seats == 0
    with pytest.raises(ValueError, match="не может быть отрицательным"):
        calculate_ranking([], seats=-1)


def test_import_preview_reports_row_numbers_and_confirmation_is_explicit(db_session):
    contents = b"email,name\nvalid@example.test,Anna\ninvalid,NoName\n"

    preview = preview_import(
        contents,
        "applicants.csv",
        required_columns=("email", "name"),
        validate_row=lambda row, _: [] if "@" in row["email"] else ["Некорректный адрес"],
    )

    assert len(preview.valid_rows) == 1
    assert preview.valid_rows[0].row_number == 2
    assert preview.errors[0].row_number == 3
    with pytest.raises(ImportConfirmationError):
        confirm_import(db_session, preview, lambda *_: None)

    valid_preview = preview_import(
        b"email\nvalid@example.test\n",
        "valid.csv",
        required_columns=("email",),
        validate_row=lambda *_: [],
    )
    applied_rows = []

    def add_user(session, values, row_number):
        applied_rows.append(row_number)
        session.add(
            User(
                email=values["email"],
                password_hash="test-hash",
                role=UserRole.APPLICANT,
            )
        )

    assert confirm_import(db_session, valid_preview, add_user) == 1
    assert applied_rows == [2]


def test_csv_export_escapes_formula_cells():
    content = export_csv([{"name": "=1+1", "points": 95}], ["name", "points"])
    rows = list(csv.reader(io.StringIO(content.decode("utf-8-sig"))))

    assert rows[1] == ["'=1+1", "95"]


def test_snils_checksum_is_validated_and_normalized():
    profile = ApplicantProfileUpdate(snils="11223344595")
    assert profile.snils == "112-233-445 95"
    with pytest.raises(ValueError, match="Контрольная сумма"):
        ApplicantProfileUpdate(snils="112-233-445 00")
