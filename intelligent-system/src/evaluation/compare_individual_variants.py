import json
from pathlib import Path

from src.database.pg_retriever import PostgresHybridRetriever
from src.evaluation.compare_multi_query import (
    QUERY_VARIANTS,
    evaluate,
)

ROOT = Path(__file__).resolve().parents[2]
GOLD_PATH = ROOT / "data/eval/retrieval_gold.json"

TOP_K = 10


def main():
    gold = json.loads(GOLD_PATH.read_text())
    retriever = PostgresHybridRetriever()

    print("\nINDIVIDUAL QUERY VARIANT EVALUATION")
    print("=" * 80)

    totals = {}

    for variant_index in range(3):
        metrics_list = []

        print(f"\nVARIANT {variant_index + 1}")
        print("-" * 80)

        for case in gold["cases"]:
            case_id = case["id"]

            judgments = {
                item["chunk_id"]: item["relevance"]
                for item in case["relevant_chunks"]
            }

            query = QUERY_VARIANTS[case_id][variant_index]

            results_raw = retriever.search(query, top_k=TOP_K)

            results = [
                (item["chunk_id"], 0.0)
                for item in results_raw
            ]

            metrics = evaluate(results, judgments)
            metrics_list.append(metrics)

            print(f"\n{case_id}: {query}")

            for metric, value in metrics.items():
                print(f"  {metric:<12}: {value:.4f}")

        totals[variant_index] = {
            metric: sum(item[metric] for item in metrics_list)
            / len(metrics_list)
            for metric in metrics_list[0]
        }

    print("\n" + "=" * 80)
    print("MACRO AVERAGE COMPARISON")

    for variant_index, metrics in totals.items():
        print(f"\nVariant {variant_index + 1}")

        for metric, value in metrics.items():
            print(f"  {metric:<12}: {value:.4f}")


if __name__ == "__main__":
    main()