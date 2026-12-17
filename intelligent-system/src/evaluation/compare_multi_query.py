import json
from pathlib import Path
from collections import defaultdict

from src.database.pg_retriever import PostgresHybridRetriever


ROOT = Path(__file__).resolve().parents[2]
GOLD_PATH = ROOT / "data/eval/retrieval_gold.json"

RRF_K = 60
TOP_K = 10

QUERY_VARIANTS = {
    "R01": [
        "Can a claim be rejected if the hospital does not attach the complete discharge summary?",
        "Hospital failed to attach the complete discharge summary",
        "Complete discharge summary is mandatory and claim is liable to rejection if missing"
    ],
    "R02": [
        "What is the grievance redressal process after claim rejection?",
        "How can a beneficiary escalate a rejected claim grievance?",
        "Grievance redressal mechanism DGNO SGRC Grievance Redressal Committee"
    ],
    "R03": [
        "What documents and records must a hospital submit for an implant procedure?",
        "The hospital did not submit the implant bill",
        "Implant sticker pasted on OT notes or procedure notes and bill of implant submitted separately"
    ],
    "R04": [
        "Is the intraocular lens barcode required for cataract surgery claims?",
        "Barcode number of the lens used during cataract surgery",
        "Following cataract surgery that implants an IOL mention attach barcode number during claims submission"
    ]
}


def fuse_results(result_lists):
    scores = defaultdict(float)

    for results in result_lists:
        for rank, item in enumerate(results, start=1):
            scores[item["chunk_id"]] += 1 / (RRF_K + rank)

    return sorted(
        scores.items(),
        key=lambda x: x[1],
        reverse=True
    )


def recall_at_k(results, relevant_ids, k):
    retrieved = {chunk_id for chunk_id, _ in results[:k]}
    return len(retrieved & relevant_ids) / len(relevant_ids)


def reciprocal_rank(results, relevant_ids):
    for rank, (chunk_id, _) in enumerate(results, start=1):
        if chunk_id in relevant_ids:
            return 1 / rank
    return 0.0


def ndcg_at_k(results, judgments, k):
    dcg = 0.0

    for rank, (chunk_id, _) in enumerate(results[:k], start=1):
        grade = judgments.get(chunk_id, 0)
        dcg += (2 ** grade - 1) / __import__("math").log2(rank + 1)

    ideal = sorted(judgments.values(), reverse=True)[:k]

    idcg = sum(
        (2 ** grade - 1) / __import__("math").log2(rank + 1)
        for rank, grade in enumerate(ideal, start=1)
    )

    return dcg / idcg if idcg else 0.0


def evaluate(results, judgments):
    direct_ids = {
        chunk_id for chunk_id, grade in judgments.items()
        if grade == 2
    }

    return {
        "recall@5": recall_at_k(results, direct_ids, 5),
        "recall@10": recall_at_k(results, direct_ids, 10),
        "mrr": reciprocal_rank(results, direct_ids),
        "ndcg@5": ndcg_at_k(results, judgments, 5)
    }


def main():
    gold = json.loads(GOLD_PATH.read_text())
    retriever = PostgresHybridRetriever()

    baseline_metrics = []
    multi_metrics = []

    print("\nMULTI-QUERY RRF EXPERIMENT")
    print("=" * 75)

    for case in gold["cases"]:
        case_id = case["id"]

        judgments = {
            item["chunk_id"]: item["relevance"]
            for item in case["relevant_chunks"]
        }

        direct_ids = {
            chunk_id for chunk_id, grade in judgments.items()
            if grade == 2
        }

        variants = QUERY_VARIANTS[case_id]

        # Baseline: original query only
        baseline_raw = retriever.search(case["query"], top_k=TOP_K)
        baseline = [
            (item["chunk_id"], 0.0)
            for item in baseline_raw
        ]

        # Experiment: retrieve independently for every query variant
        result_lists = [
            retriever.search(query, top_k=TOP_K)
            for query in variants
        ]

        fused = fuse_results(result_lists)

        base = evaluate(baseline, judgments)
        multi = evaluate(fused, judgments)

        baseline_metrics.append(base)
        multi_metrics.append(multi)

        print(f"\n{case_id}: {case['query']}")

        print("\n  BASELINE")
        for metric, value in base.items():
            print(f"    {metric:<12}: {value:.4f}")

        print("\n  MULTI-QUERY RRF")
        for metric, value in multi.items():
            print(f"    {metric:<12}: {value:.4f}")

        print("\n  Top 5 fused chunks:")
        for rank, (chunk_id, score) in enumerate(fused[:5], 1):
            grade = judgments.get(chunk_id, 0)
            print(
                f"    {rank}. {chunk_id} "
                f"(relevance={grade}, RRF={score:.5f})"
            )

    print("\n" + "=" * 75)
    print("MACRO AVERAGE COMPARISON")

    for metric in ("recall@5", "recall@10", "mrr", "ndcg@5"):
        base_avg = sum(x[metric] for x in baseline_metrics) / len(baseline_metrics)
        multi_avg = sum(x[metric] for x in multi_metrics) / len(multi_metrics)

        print(
            f"{metric:<12} Baseline={base_avg:.4f} "
            f"Multi-query={multi_avg:.4f} "
            f"Change={multi_avg - base_avg:+.4f}"
        )


if __name__ == "__main__":
    main()
