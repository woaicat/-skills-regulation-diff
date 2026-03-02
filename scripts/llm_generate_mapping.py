#!/usr/bin/env python3
import argparse
import http.client
import json
import os
import re
import sys
import time
from pathlib import Path
from urllib import request, error


DEFAULT_BASE_URL = "https://api.openai.com/v1"


def load_dotenv(path: str = ".env") -> None:
    env_path = Path.cwd() / path
    if not env_path.exists():
        return
    for line in env_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def load_json(path: str):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def load_prompt_template():
    prompt_path = Path(__file__).resolve().parents[1] / "references" / "llm-judgment-prompt.md"
    return prompt_path.read_text(encoding="utf-8")


def build_prompt(template: str, item: dict) -> str:
    new_id = item.get("new_id", "")
    new_text = item.get("new_text", "")
    candidates = item.get("candidates", [])

    lines = [template.strip(), "", "新条文：", f"- 编号：{new_id}", f"- 内容：{new_text}", ""]
    lines.append("旧条文候选（按相似度降序）：")
    if candidates:
        for cand in candidates:
            old_id = cand.get("old_id", "")
            old_text = cand.get("old_text", "")
            score = cand.get("score", "")
            lines.append(f"- {old_id}: {old_text} (score={score})")
    else:
        lines.append("- 无")
    return "\n".join(lines)


def post_json(url: str, payload: dict, api_key: str):
    data = json.dumps(payload).encode("utf-8")
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {api_key}",
    }
    req = request.Request(url, data=data, headers=headers, method="POST")
    with request.urlopen(req, timeout=120) as resp:
        return json.loads(resp.read().decode("utf-8"))


def extract_json(text: str):
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start = text.find("{")
        end = text.rfind("}")
        if start != -1 and end != -1 and end > start:
            return json.loads(text[start : end + 1])
    raise ValueError("LLM response is not valid JSON")


def normalize_ids(value):
    if value is None:
        return []
    if isinstance(value, list):
        return [str(v).strip() for v in value if str(v).strip()]
    if isinstance(value, str):
        parts = re.split(r"[;,，；\s]+", value.strip())
        return [p for p in parts if p]
    return []


def normalize_change_type(value: str) -> str:
    if not value:
        return ""
    value = str(value).strip()
    if value in {"新增", "修改", "拆分", "合并", "删除", "无实质变化"}:
        return value
    lower = value.lower()
    mapping = {
        "add": "新增",
        "new": "新增",
        "modify": "修改",
        "change": "修改",
        "split": "拆分",
        "merge": "合并",
        "delete": "删除",
        "no change": "无实质变化",
        "no-change": "无实质变化",
        "unchanged": "无实质变化",
        "no substantive change": "无实质变化",
    }
    return mapping.get(lower, value)


def get_value(data: dict, keys, default=None):
    for key in keys:
        if key in data:
            return data[key]
    return default


def call_llm(
    prompt: str,
    model: str,
    temperature: float,
    base_url: str,
    api_key: str,
    max_retries: int = 0,
    retry_sleep: float = 2.0,
):
    payload = {
        "model": model,
        "temperature": temperature,
        "messages": [
            {"role": "system", "content": "You are a regulation diff assistant."},
            {"role": "user", "content": prompt},
        ],
    }
    url = base_url.rstrip("/") + "/chat/completions"
    last_error = None
    for attempt in range(max_retries + 1):
        try:
            response = post_json(url, payload, api_key)
            content = response["choices"][0]["message"]["content"]
            return extract_json(content)
        except (
            error.HTTPError,
            error.URLError,
            http.client.IncompleteRead,
            json.JSONDecodeError,
            ValueError,
        ) as exc:
            last_error = exc
            if attempt >= max_retries:
                raise
            time.sleep(retry_sleep * (2**attempt))
    raise last_error


def main():
    load_dotenv()
    parser = argparse.ArgumentParser(
        description="Use LLM to generate mapping rows with diff description and meaning."
    )
    parser.add_argument("candidates_json", help="Candidates JSON from recall_candidates.py")
    parser.add_argument("--old-json", help="Old articles JSON for full-text lookup")
    parser.add_argument("--model", default=os.getenv("OPENAI_MODEL", "gpt-4o-mini"))
    parser.add_argument("--temperature", type=float, default=0.0)
    parser.add_argument("--base-url", default=os.getenv("OPENAI_BASE_URL", DEFAULT_BASE_URL))
    parser.add_argument("--api-key", default=os.getenv("OPENAI_API_KEY"))
    parser.add_argument("--out", default="mapping_rows.json")
    parser.add_argument(
        "--resume", action="store_true", help="Resume from existing --out file"
    )
    parser.add_argument("--sleep", type=float, default=0.0, help="Sleep seconds between calls")
    parser.add_argument("--max-retries", type=int, default=3)
    parser.add_argument("--retry-sleep", type=float, default=2.0)
    args = parser.parse_args()

    if not args.api_key:
        print("Missing OPENAI_API_KEY (or --api-key).", file=sys.stderr)
        sys.exit(1)

    candidates = load_json(args.candidates_json)
    old_text_map = {}
    if args.old_json:
        for item in load_json(args.old_json):
            old_text_map[item["article_id"]] = item["article_text"]

    prompt_template = load_prompt_template()
    rows = []
    done_ids = set()
    out_path = Path(args.out)
    if args.resume and out_path.exists():
        try:
            rows = load_json(str(out_path))
        except json.JSONDecodeError:
            print(f"Warning: failed to load existing {out_path}, starting fresh.", file=sys.stderr)
            rows = []
        for row in rows:
            new_id = row.get("新法规序号")
            if new_id:
                done_ids.add(new_id)

    for item in candidates:
        if item.get("new_id") in done_ids:
            continue
        prompt = build_prompt(prompt_template, item)
        try:
            result = call_llm(
                prompt,
                args.model,
                args.temperature,
                args.base_url,
                args.api_key,
                max_retries=args.max_retries,
                retry_sleep=args.retry_sleep,
            )
        except error.HTTPError as exc:
            body = exc.read().decode("utf-8") if exc.fp else ""
            print(f"LLM request failed: {exc} {body}", file=sys.stderr)
            sys.exit(1)
        except Exception as exc:  # pragma: no cover - network/transient
            print(f"LLM request failed: {exc}", file=sys.stderr)
            sys.exit(1)

        has_match = get_value(result, ["has_match", "hasMatch"], False)
        old_ids = normalize_ids(get_value(result, ["old_ids", "oldIds"], []))
        change_type = normalize_change_type(
            get_value(result, ["change_type", "changeType"], "")
        )
        diff_desc = get_value(result, ["diff_desc", "diffDesc"], "") or ""
        change_meaning = get_value(result, ["change_meaning", "changeMeaning"], "") or ""

        new_id = item.get("new_id", "")
        new_text = item.get("new_text", "")

        if has_match and old_ids and not change_type:
            change_type = "修改"

        if not has_match or not old_ids:
            old_ids = []
            change_type = "新增"
            diff_desc = ""
            if not change_meaning:
                print(f"Warning: missing change_meaning for {new_id}", file=sys.stderr)
        else:
            if not diff_desc:
                print(f"Warning: missing diff_desc for {new_id}", file=sys.stderr)
            if not change_meaning:
                print(f"Warning: missing change_meaning for {new_id}", file=sys.stderr)

        old_texts = []
        if old_ids:
            for oid in old_ids:
                if oid in old_text_map:
                    old_texts.append(old_text_map[oid])
                else:
                    for cand in item.get("candidates", []):
                        if cand.get("old_id") == oid:
                            old_texts.append(cand.get("old_text", ""))
                            break

        rows.append(
            {
                "新法规序号": new_id,
                "新法规条文原文": new_text,
                "对应旧法规序号": old_ids if old_ids else "无",
                "旧法规条文原文": old_texts if old_texts else "无",
                "修改类型": change_type,
                "差异点描述": diff_desc,
                "修改意义": change_meaning,
            }
        )

        with open(args.out, "w", encoding="utf-8") as f:
            json.dump(rows, f, ensure_ascii=False, indent=2)

        if args.sleep > 0:
            time.sleep(args.sleep)

    # Post-process split/merge rules
    old_to_rows = {}
    for idx, row in enumerate(rows):
        ids = normalize_ids(row.get("对应旧法规序号", []))
        if isinstance(row.get("对应旧法规序号"), str) and row["对应旧法规序号"] == "无":
            continue
        for oid in ids:
            old_to_rows.setdefault(oid, []).append(idx)

    for idx, row in enumerate(rows):
        old_ids = normalize_ids(row.get("对应旧法规序号", []))
        if row.get("修改类型") == "新增":
            row["差异点描述"] = ""
            continue
        if len(old_ids) >= 2:
            row["修改类型"] = "合并"
            continue
        if len(old_ids) == 1 and len(old_to_rows.get(old_ids[0], [])) >= 2:
            row["修改类型"] = "拆分"

    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(rows, f, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()
