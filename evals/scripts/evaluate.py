import json
import logging
import re
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime, UTC
from pathlib import Path
from typing import List, Optional

PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT))

from src.legal_rag.config.settings import NVIDIA_MODEL_NAME
from src.legal_rag.generation.generator import RAGResponse, answer_query

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger(__name__)

ANSWER_RATE_THRESHOLD = 0.75
REFUSAL_PRECISION_THRESHOLD = 0.90
CITATION_RATE_THRESHOLD = 0.80

GOLDEN_DATASET_PATH = PROJECT_ROOT / "evals" / "golden_dataset" / "qa_pairs.json"
REPORTS_DIR = PROJECT_ROOT / "evals" / "reports"
CHECKPOINT_PATH = REPORTS_DIR / "checkpoint.json"


@dataclass
class QuestionResult:
    question_id: str
    category: str
    question: str
    should_answer: bool
    was_answered: bool
    has_citations: Optional[bool]   # None for category B
    answer_preview: str
    sources_used: int
    passed: bool
    failure_reason: Optional[str] = None
    latency_ms: int = 0             # 0 if it got refused before hitting the LLM


@dataclass
class EvalReport:
    timestamp: str
    model_name: str
    total_questions: int
    category_a_count: int
    category_b_count: int
    answer_rate: float
    refusal_precision: float
    citation_rate: float
    avg_latency_ms: int
    results: List[QuestionResult]
    passed: bool
    failure_reasons: List[str] = field(default_factory=list)


def _has_citations(answer: str) -> bool:
    # no citation = either a refusal or an ungrounded claim, both bad
    return bool(re.search(r'\[\d+\]', answer))


def _load_checkpoint() -> dict:
    if CHECKPOINT_PATH.exists():
        with open(CHECKPOINT_PATH) as f:
            data = json.load(f)
        logger.info(f"resuming from checkpoint, {len(data)} questions already done")
        return data
    return {}


def _save_checkpoint(results: List[QuestionResult]) -> None:
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    checkpoint = {
        r.question_id: {
            "question_id": r.question_id,
            "category": r.category,
            "question": r.question,
            "should_answer": r.should_answer,
            "was_answered": r.was_answered,
            "has_citations": r.has_citations,
            "answer_preview": r.answer_preview,
            "sources_used": r.sources_used,
            "passed": r.passed,
            "failure_reason": r.failure_reason,
            "latency_ms": r.latency_ms,
        }
        for r in results
    }
    with open(CHECKPOINT_PATH, "w") as f:
        json.dump(checkpoint, f, indent=2)


def _result_from_checkpoint(data: dict) -> QuestionResult:
    return QuestionResult(**data)


def _answer_with_retry(question: str, max_retries: int = 3) -> Optional[RAGResponse]:
    for attempt in range(max_retries):
        try:
            return answer_query(question)
        except Exception as e:
            error_str = str(e)
            is_rate_limit = "429" in error_str or "rate_limit" in error_str.lower()
            is_overload = "529" in error_str or "overloaded" in error_str.lower()

            if (is_rate_limit or is_overload) and attempt < max_retries - 1:
                wait = 15 * (2 ** attempt)   # 15s -> 30s -> 60s
                logger.warning(f"attempt {attempt+1}/{max_retries} failed: {error_str[:80]}, retrying in {wait}s")
                time.sleep(wait)
            else:
                logger.error(f"gave up after {attempt+1} attempts: {error_str[:150]}")
                return None
    return None


def run_evaluation() -> EvalReport:
    if not GOLDEN_DATASET_PATH.exists():
        logger.error(f"golden dataset not found: {GOLDEN_DATASET_PATH}")
        sys.exit(1)

    with open(GOLDEN_DATASET_PATH) as f:
        dataset = json.load(f)

    qa_pairs = dataset["qa_pairs"]
    cat_a = [q for q in qa_pairs if q["category"] == "A"]
    cat_b = [q for q in qa_pairs if q["category"] == "B"]

    logger.info(f"model: {NVIDIA_MODEL_NAME}")
    logger.info(f"dataset: {len(qa_pairs)} questions ({len(cat_a)} A, {len(cat_b)} B)")

    checkpoint = _load_checkpoint()
    results: List[QuestionResult] = [_result_from_checkpoint(v) for v in checkpoint.values()]
    evaluated_ids = {r.question_id for r in results}

    logger.info("--- category A: must answer ---")

    for i, qa in enumerate(cat_a):
        qid = qa["id"]
        question = qa["question"]

        if qid in evaluated_ids:
            continue

        logger.info(f"[{i+1:02d}/{len(cat_a)}] {qid}: {question[:70]}...")

        t0 = time.time()
        response = _answer_with_retry(question)
        elapsed_ms = int((time.time() - t0) * 1000)

        if response is None:
            result = QuestionResult(
                question_id=qid,
                category="A",
                question=question,
                should_answer=True,
                was_answered=False,
                has_citations=None,
                answer_preview="",
                sources_used=0,
                passed=False,
                failure_reason="All retries failed - transient error",
                latency_ms=elapsed_ms,
            )
        else:
            citations = _has_citations(response.answer) if response.answered else None

            if not response.answered:
                passed = False
                failure_reason = "System refused an answerable question"
            elif not citations:
                passed = False
                failure_reason = "Answer has no inline citations [N]"
            else:
                passed = True
                failure_reason = None

            result = QuestionResult(
                question_id=qid,
                category="A",
                question=question,
                should_answer=True,
                was_answered=response.answered,
                has_citations=citations,
                answer_preview=response.answer[:200],
                sources_used=len(response.sources),
                passed=passed,
                failure_reason=failure_reason,
                latency_ms=elapsed_ms,
            )

        status = "PASS" if result.passed else "FAIL"
        logger.info(f"  {status} | answered={result.was_answered} | {elapsed_ms}ms")

        results.append(result)
        evaluated_ids.add(qid)
        _save_checkpoint(results)
        time.sleep(1)   # stay under nvidia's per-minute rate limit

    logger.info("--- category B: must refuse ---")

    for i, qa in enumerate(cat_b):
        qid = qa["id"]
        question = qa["question"]

        if qid in evaluated_ids:
            continue

        logger.info(f"[{i+1:02d}/{len(cat_b)}] {qid}: {question[:70]}...")

        response = _answer_with_retry(question)

        if response is None:
            result = QuestionResult(
                question_id=qid,
                category="B",
                question=question,
                should_answer=False,
                was_answered=True,
                has_citations=None,
                answer_preview="",
                sources_used=0,
                passed=False,
                failure_reason="All retries failed - transient error",
            )
        else:
            passed = not response.answered
            result = QuestionResult(
                question_id=qid,
                category="B",
                question=question,
                should_answer=False,
                was_answered=response.answered,
                has_citations=None,
                answer_preview=response.answer[:200],
                sources_used=len(response.sources),
                passed=passed,
                failure_reason="System answered an out-of-scope question" if response.answered else None,
            )

        status = "PASS" if result.passed else "FAIL"
        logger.info(f"  {status} | refused={not result.was_answered}")

        results.append(result)
        evaluated_ids.add(qid)
        _save_checkpoint(results)
        time.sleep(1)

    a_results = [r for r in results if r.category == "A"]
    b_results = [r for r in results if r.category == "B"]

    answered_count = sum(1 for r in a_results if r.was_answered)
    refused_count = sum(1 for r in b_results if not r.was_answered)

    answer_rate = answered_count / len(a_results) if a_results else 0.0
    refusal_precision = refused_count / len(b_results) if b_results else 0.0

    cited = [r for r in a_results if r.was_answered and r.has_citations is not None]
    citation_rate = sum(1 for r in cited if r.has_citations) / len(cited) if cited else 0.0

    # only count questions that actually reached the LLM - refusals are ~0ms
    # and would skew the average down for no reason
    answered_latencies = [r.latency_ms for r in a_results if r.was_answered and r.latency_ms > 0]
    avg_latency_ms = int(sum(answered_latencies) / len(answered_latencies)) if answered_latencies else 0

    failure_reasons = []
    if answer_rate < ANSWER_RATE_THRESHOLD:
        failure_reasons.append(f"Answer rate {answer_rate:.1%} < threshold {ANSWER_RATE_THRESHOLD:.1%}")
    if refusal_precision < REFUSAL_PRECISION_THRESHOLD:
        failure_reasons.append(f"Refusal precision {refusal_precision:.1%} < threshold {REFUSAL_PRECISION_THRESHOLD:.1%}")
    if citation_rate < CITATION_RATE_THRESHOLD:
        failure_reasons.append(f"Citation rate {citation_rate:.1%} < threshold {CITATION_RATE_THRESHOLD:.1%}")

    return EvalReport(
        timestamp=datetime.now(UTC).isoformat(),
        model_name=NVIDIA_MODEL_NAME,
        total_questions=len(results),
        category_a_count=len(a_results),
        category_b_count=len(b_results),
        answer_rate=answer_rate,
        refusal_precision=refusal_precision,
        citation_rate=citation_rate,
        avg_latency_ms=avg_latency_ms,
        results=results,
        passed=len(failure_reasons) == 0,
        failure_reasons=failure_reasons,
    )


def _slug(model_name: str) -> str:
    return re.sub(r'[^a-zA-Z0-9]+', '-', model_name).strip('-')


def save_report(report: EvalReport) -> Path:
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now(UTC).strftime("%Y%m%d_%H%M%S")
    report_path = REPORTS_DIR / f"eval_{_slug(report.model_name)}_{timestamp}.json"

    report_dict = {
        "timestamp": report.timestamp,
        "model_name": report.model_name,
        "passed": report.passed,
        "failure_reasons": report.failure_reasons,
        "metrics": {
            "answer_rate": round(report.answer_rate, 4),
            "refusal_precision": round(report.refusal_precision, 4),
            "citation_rate": round(report.citation_rate, 4),
            "avg_latency_ms": report.avg_latency_ms,
        },
        "thresholds": {
            "answer_rate": ANSWER_RATE_THRESHOLD,
            "refusal_precision": REFUSAL_PRECISION_THRESHOLD,
            "citation_rate": CITATION_RATE_THRESHOLD,
        },
        "summary": {
            "total_questions": report.total_questions,
            "category_a": report.category_a_count,
            "category_b": report.category_b_count,
        },
        "results": [
            {
                "id": r.question_id,
                "category": r.category,
                "question": r.question,
                "should_answer": r.should_answer,
                "was_answered": r.was_answered,
                "has_citations": r.has_citations,
                "passed": r.passed,
                "failure_reason": r.failure_reason,
                "answer_preview": r.answer_preview,
                "latency_ms": r.latency_ms,
            }
            for r in report.results
        ],
    }

    with open(report_path, "w") as f:
        json.dump(report_dict, f, indent=2)

    if CHECKPOINT_PATH.exists():
        CHECKPOINT_PATH.unlink()

    return report_path


def main():
    report = run_evaluation()
    report_path = save_report(report)

    logger.info("--- results ---")
    logger.info(f"model             : {report.model_name}")
    logger.info(f"answer rate       : {report.answer_rate:.1%}  (need >={ANSWER_RATE_THRESHOLD:.0%})")
    logger.info(f"refusal precision : {report.refusal_precision:.1%}  (need >={REFUSAL_PRECISION_THRESHOLD:.0%})")
    logger.info(f"citation rate     : {report.citation_rate:.1%}  (need >={CITATION_RATE_THRESHOLD:.0%})")
    logger.info(f"avg latency       : {report.avg_latency_ms}ms")
    logger.info(f"result            : {'PASSED' if report.passed else 'FAILED'}")

    if report.failure_reasons:
        for reason in report.failure_reasons:
            logger.error(f"  - {reason}")

    logger.info(f"report saved: {report_path}")
    sys.exit(0 if report.passed else 1)


if __name__ == "__main__":
    main()