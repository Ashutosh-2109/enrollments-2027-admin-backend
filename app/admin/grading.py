"""Score the questions assigned to an attempt. Never expose the key to students."""

from datetime import datetime, timezone

from pydantic import BaseModel

from app.admin.applications import unique_applications
from app.config import Settings
from app.db.models import Question, QuestionType, Response, ResultStatus, Round, RoundResult
from app.db.repository import (
    ApplicationsRepository, AttemptsRepository, QuestionsRepository,
    ResponsesRepository, ResultsRepository, RoundsRepository,
)


class McqGrade(BaseModel):
    earned: int
    possible: int
    written_questions: int


def calculate_grade(
    assigned: list[str], pool: dict[str, Question], answers: list[Response],
) -> McqGrade | None:
    """Missing questions or unknown assignments need a human review."""
    ids = set(assigned)
    if not ids or not ids.issubset(pool):
        return None
    mcqs = [pool[key] for key in ids if pool[key].type is QuestionType.MCQ]
    if not mcqs:
        return None
    submitted = {answer.id: answer.response for answer in answers}
    return McqGrade(
        earned=sum(submitted.get(question.id) == question.correct for question in mcqs),
        possible=len(mcqs),
        written_questions=len(ids) - len(mcqs),
    )


def grade_round(
    settings: Settings, record: Round, rounds: RoundsRepository,
    applications: ApplicationsRepository, attempts: AttemptsRepository,
    questions: QuestionsRepository, responses: ResponsesRepository, results: ResultsRepository,
) -> Round:
    """Finish a closed round in retryable batches, keeping manual totals intact."""
    cycle, number = record.cycle, record.number
    assignments = attempts.round_assignments(cycle, number)
    if assignments:
        owners = unique_applications(applications.get_applications_by_cycle(cycle), set(assignments))
        existing = {r.application_id: r for r in results.get_latest_results_for_round(cycle, number)}
        pools = {}
        # Never replace a manually entered total, even zero.
        ids = [key for key in owners if key not in existing or existing[key].mcq_score is not None]
        for start in range(0, len(ids), 50):
            pending = []
            batch = {key: assignments[key] for key in ids[start:start + 50]}
            answers = responses.get_response_page(cycle, number, batch)
            for key, assigned in batch.items():
                previous = existing.get(key)
                app = owners[key]
                code = app.subdomain_code
                if code not in pools:
                    pools[code] = {q.id: q for q in questions.get_questions_for_subdomain(cycle, number, code)}
                grade = calculate_grade(assigned, pools[code], answers[key])
                if not grade:
                    continue
                written = previous.written_score if previous else None
                if grade.written_questions and written is None:
                    continue  # The reviewer still needs to mark the written questions.
                if not grade.written_questions and written is not None:
                    continue  # Do not discard a human review if the question type changed.
                if previous and previous.mcq_score == grade.earned:
                    continue  # Preserve cutoff decisions on a retry.
                now = datetime.now(timezone.utc)
                result = RoundResult(
                    cycle=cycle, round_number=number, application_id=key,
                    score=grade.earned + (written or 0), mcq_score=grade.earned,
                    written_score=written, status=ResultStatus.PENDING,
                    created_at=previous.created_at if previous else now, last_modified_at=now,
                )
                pending.append(results.score_write(result, app.user_id, previous))
            if pending:
                results.save_grades(record, pending)
    return rounds.save_review(record, settings.published_rounds)
