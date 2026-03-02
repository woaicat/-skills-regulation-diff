#!/usr/bin/env python3
import argparse
import json
from difflib import SequenceMatcher


def similarity(a: str, b: str) -> float:
    return SequenceMatcher(None, a, b).ratio()


def load_articles(path: str):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def recall(new_articles, old_articles, topk: int, threshold: float):
    results = []
    for new in new_articles:
        scored = []
        for old in old_articles:
            score = similarity(new["article_text"], old["article_text"])
            if score >= threshold:
                scored.append(
                    {
                        "old_id": old["article_id"],
                        "old_text": old["article_text"],
                        "score": round(score, 4),
                    }
                )
        scored.sort(key=lambda x: x["score"], reverse=True)
        results.append(
            {
                "new_id": new["article_id"],
                "new_text": new["article_text"],
                "candidates": scored[:topk],
            }
        )
    return results


def main():
    parser = argparse.ArgumentParser(description="Recall old-article candidates by similarity.")
    parser.add_argument("new_json", help="JSON from extract_articles.py for new regulation")
    parser.add_argument("old_json", help="JSON from extract_articles.py for old regulation")
    parser.add_argument("--topk", type=int, default=5, help="Top-K candidates to keep")
    parser.add_argument("--threshold", type=float, default=0.3, help="Similarity threshold")
    parser.add_argument("--out", help="Output JSON file (default: stdout)")
    args = parser.parse_args()

    new_articles = load_articles(args.new_json)
    old_articles = load_articles(args.old_json)
    results = recall(new_articles, old_articles, args.topk, args.threshold)

    output = json.dumps(results, ensure_ascii=False, indent=2)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            f.write(output)
    else:
        print(output)


if __name__ == "__main__":
    main()
