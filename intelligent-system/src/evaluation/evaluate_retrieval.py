import json
import math
from pathlib import Path

from src.database.pg_retriever import PostgresHybridRetriever


ROOT = Path(__file__).resolve().parents[2]
GOLD_PATH = ROOT / "data" / "eval" / "retrieval_gold.json"


def recall_at_k(results, relevant_ids, k):
    retrieved_ids = {
        item["chunk_id"] for item in results[:k]
    }

    if not relevant_ids:
        return 0.0

    return len(retrieved_ids & relevant_ids) / len(relevant_ids)


def reciprocal_rank(results, relevant_ids):
    for rank, item in enumerate(results, start=1):
        if item["chunk_id"] in relevant_ids:
            return 1.0 / rank

    return 0.0


def ndcg_at_k(results, relevance_grades, k):
    dcg = 0.0

    for rank, item in enumerate(results[:k], start=1):
        relevance = relevance_grades.get(item["chunk_id"], 0)
        dcg += (2 ** relevance - 1) / math.log2(rank + 1)

    ideal_grades = sorted(
        relevance_grades.values(),
        reverse=True
    )[:k]

    idcg = sum(
        (2 ** grade - 1) / math.log2(rank + 1)
        for rank, grade in enumerate(ideal_grades, start=1)
    )

    return dcg / idcg if idcg else 0.0


def main():
    data = json.loads(GOLD_PATH.read_text())

    retriever = PostgresHybridRetriever()

    case_metrics = []

    print("\nRETRIEVAL EVALUATION")
    print("=" * 75)

    for case in data["cases"]:
        query = case["query"]

        judgments = {
            item["chunk_id"]: item["relevance"]
            for item in case["relevant_chunks"]
        }

        # Only grade-2 chunks count as direct evidence for recall/MRR.
        direct_ids = {
            chunk_id
            for chunk_id, grade in judgments.items()
            if grade == 2
        }

        results = retriever.search(query, top_k=10)

        metrics = {
            "recall@5": recall_at_k(results, direct_ids, 5),
            "recall@10": recall_at_k(results, direct_ids, 10),
            "mrr": reciprocal_rank(results, direct_ids),
            "ndcg@5": ndcg_at_k(results, judgments, 5),
        }

        case_metrics.append(metrics)

        print(f"\n{case['id']}: {query}")

        for name, value in metrics.items():
            print(f"  {name:<12}: {value:.4f}")

        print("  Top retrieved chunks:")
        for rank, item in enumerate(results[:5], start=1):
            grade = judgments.get(item["chunk_id"], 0)
            print(
                f"    {rank}. {item['chunk_id']} "
                f"(relevance={grade})"
            )

    print("\n" + "=" * 75)
    print("OVERALL RESULTS (MACRO AVERAGE)")

    for metric in ("recall@5", "recall@10", "mrr", "ndcg@5"):
        average = sum(
            item[metric] for item in case_metrics
        ) / len(case_metrics)

        print(f"{metric:<12}: {average:.4f}")


if __name__ == "__main__":
    main()
