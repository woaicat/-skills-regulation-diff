#!/usr/bin/env python3
import argparse
import json
import re


def load_json(path: str):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def normalize_ids(value):
    if value is None:
        return []
    if isinstance(value, list):
        return [v.strip() for v in value if str(v).strip() and str(v).strip() != "无"]
    if isinstance(value, str):
        if value.strip() == "" or value.strip() == "无":
            return []
        parts = re.split(r"[;,，；\s]+", value.strip())
        return [p for p in parts if p and p != "无"]
    return []


def collect_matched_old_ids(mapping_rows):
    matched = set()
    for row in mapping_rows:
        if not isinstance(row, dict):
            continue
        old_ids = None
        for key in ("old_ids", "old_id", "对应旧法规序号"):
            if key in row:
                old_ids = row[key]
                break
        for oid in normalize_ids(old_ids):
            matched.add(oid)
    return matched


def build_deletions(old_articles, matched_old_ids):
    deletions = []
    for old in old_articles:
        old_id = old.get("article_id")
        if old_id in matched_old_ids:
            continue
        deletions.append(
            {
                "新法规序号": "无",
                "新法规条文": "无",
                "对应旧法规序号": old_id,
                "旧法规条文": old.get("article_text", ""),
                "修改类型": "删除",
                "差异点描述": "旧法规条文未在新法规中找到对应条文。",
                "修改意义": "对应监管要求被移除或合并，请结合上下文确认合规影响。",
            }
        )
    return deletions


def main():
    parser = argparse.ArgumentParser(
        description="Fill deletion rows based on unmatched old articles."
    )
    parser.add_argument("old_json", help="Old regulation articles JSON")
    parser.add_argument(
        "mapping_json",
        help="Mapping rows JSON (list of dicts with old_ids/old_id/对应旧法规序号)",
    )
    parser.add_argument("--out", help="Output JSON file (default: stdout)")
    args = parser.parse_args()

    old_articles = load_json(args.old_json)
    mapping_rows = load_json(args.mapping_json)
    matched_old_ids = collect_matched_old_ids(mapping_rows)
    deletions = build_deletions(old_articles, matched_old_ids)

    output = json.dumps(deletions, ensure_ascii=False, indent=2)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            f.write(output)
    else:
        print(output)


if __name__ == "__main__":
    main()
