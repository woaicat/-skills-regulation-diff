#!/usr/bin/env python3
import argparse
import csv
import http.client
import json
import os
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


def load_prompt_template() -> str:
    prompt_path = Path(__file__).resolve().parents[1] / "references" / "summary-prompt.md"
    return prompt_path.read_text(encoding="utf-8")


def trim_text(text: str, max_len: int) -> str:
    text = " ".join(text.split())
    if len(text) <= max_len:
        return text
    return text[:max_len].rstrip() + "…"


def load_rows(path: str):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def build_changes_block(rows, max_len: int) -> str:
    lines = []
    for idx, row in enumerate(rows, 1):
        change_type = row.get("修改类型", "").strip()
        new_id = row.get("新法规序号", "").strip()
        old_ids = row.get("对应旧法规序号", "").strip()
        diff_desc = row.get("差异点描述", "").strip()
        change_meaning = row.get("修改意义", "").strip()
        new_text = row.get("新法规条文原文", "").strip()
        old_text = row.get("旧法规条文原文", "").strip()

        parts = [f"{idx}. {new_id} | {change_type} | 对应旧: {old_ids}"]
        if change_type == "新增" and new_text:
            parts.append(f"新条文: {trim_text(new_text, max_len)}")
        elif change_type == "删除" and old_text:
            parts.append(f"旧条文: {trim_text(old_text, max_len)}")
        if diff_desc:
            parts.append(f"差异: {trim_text(diff_desc, max_len)}")
        if change_meaning:
            parts.append(f"意义: {trim_text(change_meaning, max_len)}")
        lines.append(" ".join(parts))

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


def call_llm(
    prompt: str,
    model: str,
    temperature: float,
    base_url: str,
    api_key: str,
    max_retries: int,
    retry_sleep: float,
):
    payload = {
        "model": model,
        "temperature": temperature,
        "messages": [
            {"role": "system", "content": "You are a regulation summary assistant."},
            {"role": "user", "content": prompt},
        ],
    }
    url = base_url.rstrip("/") + "/chat/completions"
    last_error = None
    for attempt in range(max_retries + 1):
        try:
            response = post_json(url, payload, api_key)
            return response["choices"][0]["message"]["content"]
        except (
            error.HTTPError,
            error.URLError,
            http.client.IncompleteRead,
            json.JSONDecodeError,
        ) as exc:
            last_error = exc
            if attempt >= max_retries:
                raise
            time.sleep(retry_sleep * (2**attempt))
    raise last_error


def main():
    load_dotenv()
    parser = argparse.ArgumentParser(
        description="Generate a summary document based on final_table.csv."
    )
    parser.add_argument("final_table_csv", help="Path to final_table.csv")
    parser.add_argument("--out", default="summary.md", help="Output Markdown file")
    parser.add_argument("--model", default=os.getenv("OPENAI_MODEL", "gpt-4o-mini"))
    parser.add_argument("--temperature", type=float, default=0.2)
    parser.add_argument("--base-url", default=os.getenv("OPENAI_BASE_URL", DEFAULT_BASE_URL))
    parser.add_argument("--api-key", default=os.getenv("OPENAI_API_KEY"))
    parser.add_argument("--include-unchanged", action="store_true")
    parser.add_argument("--max-len", type=int, default=320)
    parser.add_argument("--max-retries", type=int, default=3)
    parser.add_argument("--retry-sleep", type=float, default=2.0)
    args = parser.parse_args()

    if not args.api_key:
        print("Missing OPENAI_API_KEY (or --api-key).", file=sys.stderr)
        sys.exit(1)

    rows = load_rows(args.final_table_csv)
    if not args.include_unchanged:
        rows = [r for r in rows if r.get("修改类型", "").strip() != "无实质变化"]

    changes_block = build_changes_block(rows, args.max_len)
    template = load_prompt_template()
    prompt = template.replace("<<CHANGES_BLOCK>>", changes_block)

    try:
        content = call_llm(
            prompt,
            args.model,
            args.temperature,
            args.base_url,
            args.api_key,
            args.max_retries,
            args.retry_sleep,
        )
    except error.HTTPError as exc:
        body = exc.read().decode("utf-8") if exc.fp else ""
        print(f"LLM request failed: {exc} {body}", file=sys.stderr)
        sys.exit(1)
    except Exception as exc:  # pragma: no cover - network/transient
        print(f"LLM request failed: {exc}", file=sys.stderr)
        sys.exit(1)

    with open(args.out, "w", encoding="utf-8") as f:
        f.write(content.strip() + "\n")


if __name__ == "__main__":
    main()
