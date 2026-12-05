from dataclasses import dataclass
from typing import Iterable

from app.models.entities import Application
from app.models.enums import ApplicationStatus


_RANKABLE_STATUSES = {
    ApplicationStatus.SUBMITTED,
    ApplicationStatus.UNDER_REVIEW,
    ApplicationStatus.RESERVE,
    ApplicationStatus.ENROLLED,
}


@dataclass(frozen=True)
class RankedApplicant:
    application_id: int
    applicant_id: int
    full_name: str
    exam_points: int
    achievement_points: int
    total_points: int
    rank: int
    within_plan: bool
    free_seats: int


def calculate_ranking(
    applications: Iterable[Application], seats: int
) -> list[RankedApplicant]:
    """Рассчитывает рейтинг по сумме ЕГЭ и индивидуальных достижений."""
    if seats < 0:
        raise ValueError("Количество мест не может быть отрицательным.")

    candidates: list[tuple[Application, str, int, int, int]] = []
    for application in applications:
        if ApplicationStatus(application.status) not in _RANKABLE_STATUSES:
            continue

        applicant = application.applicant
        exam_points = sum(score.score for score in applicant.exam_scores)
        achievement_points = applicant.individual_achievement_points
        full_name = " ".join(
            part
            for part in (applicant.last_name, applicant.first_name, applicant.middle_name)
            if part
        )
        candidates.append(
            (
                application,
                full_name,
                exam_points,
                achievement_points,
                exam_points + achievement_points,
            )
        )

    candidates.sort(
        key=lambda item: (-item[4], item[1].casefold(), item[0].id)
    )

    ranking: list[RankedApplicant] = []
    for position, (application, full_name, exam, achievements, total) in enumerate(
        candidates, start=1
    ):
        ranking.append(
            RankedApplicant(
                application_id=application.id,
                applicant_id=application.applicant_id,
                full_name=full_name,
                exam_points=exam,
                achievement_points=achievements,
                total_points=total,
                rank=position,
                within_plan=position <= seats,
                free_seats=max(seats - position, 0),
            )
        )
    return ranking
