"""Deterministic scoring, classification, and priority calculation helpers."""

from typing import Optional


def classify_accuracy(accuracy: Optional[float], attempted_questions: int, exam_frequency: int = 0) -> str:
    """Classify topic mastery into weak, medium, strong, or not-assessed states."""
    if attempted_questions <= 0 or accuracy is None:
        if exam_frequency > 0:
            return "not_assessed_high_priority"
        return "not_assessed"
    if accuracy < 0.5:
        return "weak"
    if accuracy < 0.8:
        return "medium"
    return "strong"


def calculate_priority_score(
    accuracy: Optional[float],
    attempted_questions: int,
    exam_frequency: int = 0,
    max_exam_frequency: int = 1,
    syllabus_weightage: float = 1.0,
) -> float:
    """Compute comparable topic priority score.

    Formula: (1 - accuracy) * (1 + normalized_frequency_boost)
    where normalized_frequency_boost scales exam frequency cleanly across topics.
    """
    norm_denom = max(1, max_exam_frequency)
    # Use capped frequency scaled so raw frequency up to 5 contributes 0.2 per hit, normalized for larger counts
    effective_freq = min(exam_frequency, 10) if max_exam_frequency <= 10 else (exam_frequency / norm_denom) * 10
    freq_factor = 1.0 + (effective_freq * 0.2)

    if attempted_questions <= 0 or accuracy is None:
        # Unattempted high-weightage topics get an estimated high priority (distinct from measured weakness)
        base_need = 0.75 * max(0.5, min(2.0, syllabus_weightage))
        return round(base_need * freq_factor, 4)

    return round((1.0 - accuracy) * freq_factor, 4)


def determine_confidence(attempted_questions: int) -> str:
    """Estimate diagnostic confidence from sample size of attempted questions."""
    if attempted_questions <= 0:
        return "unassessed"
    if attempted_questions <= 2:
        return "low"
    if attempted_questions <= 5:
        return "medium"
    return "high"
