from datetime import UTC, datetime

from app.models.entities import Application, HistoryEntry
from app.models.enums import ApplicationStatus


ALLOWED_TRANSITIONS: dict[ApplicationStatus, frozenset[ApplicationStatus]] = {
    ApplicationStatus.DRAFT: frozenset(
        {ApplicationStatus.SUBMITTED, ApplicationStatus.WITHDRAWN}
    ),
    ApplicationStatus.SUBMITTED: frozenset(
        {ApplicationStatus.UNDER_REVIEW, ApplicationStatus.WITHDRAWN}
    ),
    ApplicationStatus.UNDER_REVIEW: frozenset(
        {
            ApplicationStatus.NEEDS_CORRECTION,
            ApplicationStatus.ENROLLED,
            ApplicationStatus.REJECTED,
            ApplicationStatus.RESERVE,
            ApplicationStatus.WITHDRAWN,
        }
    ),
    ApplicationStatus.NEEDS_CORRECTION: frozenset(
        {ApplicationStatus.SUBMITTED, ApplicationStatus.WITHDRAWN}
    ),
    ApplicationStatus.RESERVE: frozenset(
        {
            ApplicationStatus.ENROLLED,
            ApplicationStatus.REJECTED,
            ApplicationStatus.WITHDRAWN,
        }
    ),
    ApplicationStatus.ENROLLED: frozenset(),
    ApplicationStatus.REJECTED: frozenset({ApplicationStatus.WITHDRAWN}),
    ApplicationStatus.WITHDRAWN: frozenset(),
}


class InvalidStatusTransition(ValueError):
    """Недопустимая смена статуса заявления."""


def change_application_status(
    application: Application,
    new_status: ApplicationStatus,
    *,
    actor_id: int | None,
    comment: str | None = None,
    changed_at: datetime | None = None,
) -> HistoryEntry:
    current_status = ApplicationStatus(application.status)
    target_status = ApplicationStatus(new_status)
    if target_status not in ALLOWED_TRANSITIONS[current_status]:
        raise InvalidStatusTransition(
            f"Нельзя изменить статус «{current_status.value}» "
            f"на «{target_status.value}»."
        )

    changed_at = changed_at or datetime.now(UTC)
    application.status = target_status
    if target_status == ApplicationStatus.SUBMITTED:
        application.submitted_at = changed_at

    history_entry = HistoryEntry(
        applicant_id=application.applicant_id,
        actor_id=actor_id,
        field_name="status",
        old_value=current_status.value,
        new_value=target_status.value,
        comment=comment,
        created_at=changed_at,
    )
    application.history_entries.append(history_entry)
    return history_entry
