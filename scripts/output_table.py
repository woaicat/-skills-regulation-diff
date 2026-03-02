#!/usr/bin/env python3
import argparse
import json


FIELDS = [
    "新法规序号",
    "新法规条文原文",
    "对应旧法规序号",
    "旧法规条文原文",
    "修改类型",
    "差异点描述",
    "修改意义",
]

KEY_ALIASES = {
    "新法规序号": ["新法规序号", "new_id"],
    "新法规条文原文": ["新法规条文原文", "新法规条文", "new_text"],
    "对应旧法规序号": ["对应旧法规序号", "old_ids", "old_id"],
    "旧法规条文原文": ["旧法规条文原文", "旧法规条文", "old_text"],
    "修改类型": ["修改类型", "change_type"],
    "差异点描述": ["差异点描述", "diff_desc"],
    "修改意义": ["修改意义", "change_meaning"],
}


def load_json(path: str):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def first_value(row, keys):
    for key in keys:
        if key in row:
            return row[key]
    return ""


def normalize_value(value):
    if value is None:
        return ""
    if isinstance(value, list):
        return ", ".join(str(v) for v in value if str(v).strip())
    return str(value)


def to_row(row):
    output = []
    for field in FIELDS:
        value = first_value(row, KEY_ALIASES[field])
        output.append(normalize_value(value))
    return output


def to_markdown(rows):
    header = "| " + " | ".join(FIELDS) + " |"
    sep = "| " + " | ".join(["---"] * len(FIELDS)) + " |"
    body = ["| " + " | ".join(to_row(r)) + " |" for r in rows]
    return "\n".join([header, sep] + body)


def main():
    parser = argparse.ArgumentParser(description="Merge rows and output final Markdown table.")
    parser.add_argument("mapping_json", help="Mapping rows JSON (list)")
    parser.add_argument("deletions_json", help="Deletion rows JSON (list)")
    parser.add_argument("--out", help="Output Markdown file (default: stdout)")
    args = parser.parse_args()

    mapping_rows = load_json(args.mapping_json)
    deletion_rows = load_json(args.deletions_json)
    rows = list(mapping_rows) + list(deletion_rows)

    output = to_markdown(rows)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            f.write(output)
    else:
        print(output)


if __name__ == "__main__":
    main()
