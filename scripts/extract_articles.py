#!/usr/bin/env python3
import argparse
import json
import re
import sys

ARTICLE_RE = re.compile(
    r"^[\s\u3000]*(第[0-9一二三四五六七八九十百千]+条(?:之[一二三四五六七八九十])?)",
    re.M,
)


def load_docx_text(path: str) -> str:
    try:
        from docx import Document
    except ImportError:
        print("Missing dependency: python-docx. Install with: pip install python-docx", file=sys.stderr)
        sys.exit(1)

    doc = Document(path)
    paras = [p.text for p in doc.paragraphs if p.text]
    return "\n".join(paras)


def split_articles(text: str):
    matches = list(ARTICLE_RE.finditer(text))
    if not matches:
        return []

    articles = []
    for i, match in enumerate(matches):
        start = match.start()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        block = text[start:end].strip()
        block = re.sub(r"\s+", " ", block)
        articles.append(
            {
                "article_id": match.group(1),
                "article_text": block,
            }
        )
    return articles


def main():
    parser = argparse.ArgumentParser(description="Extract articles from a DOCX regulation file.")
    parser.add_argument("docx", help="Path to .docx file")
    parser.add_argument("--out", help="Output JSON file (default: stdout)")
    args = parser.parse_args()

    text = load_docx_text(args.docx)
    articles = split_articles(text)

    output = json.dumps(articles, ensure_ascii=False, indent=2)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            f.write(output)
    else:
        print(output)


if __name__ == "__main__":
    main()
