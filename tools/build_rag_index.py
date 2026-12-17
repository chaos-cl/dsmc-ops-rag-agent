#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Build heading-aware, code/table-preserving RAG chunks from rag_kb/docs/*.md.
Python 3.6+ standard library only, zero external dependencies.
"""

import glob
import json
import os
import re
import sys

KIT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOCS_DIR = os.path.join(KIT_ROOT, "rag_kb", "docs")
OUT_JSONL = os.path.join(KIT_ROOT, "rag_kb", "chunks.jsonl")
OUT_MANIFEST = os.path.join(KIT_ROOT, "rag_kb", "manifest.json")

MAX_CHUNK_CHARS = 1400


def parse_frontmatter(text):
    meta = {}
    body = text
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n(.*)$", text, re.S)
    if not m:
        return meta, body
    raw_yaml, body = m.group(1), m.group(2)
    for line in raw_yaml.splitlines():
        line = line.strip()
        if not line or ":" not in line:
            continue
        k, v = line.split(":", 1)
        k = k.strip()
        v = v.strip()
        if v.startswith("[") and v.endswith("]"):
            inner = v[1:-1].strip()
            meta[k] = [x.strip().strip("'\"") for x in inner.split(",") if x.strip()] if inner else []
        else:
            meta[k] = v.strip("'\"")
    return meta, body


def split_sections_safe(body):
    """Split markdown by ## / ### headings without ever splitting inside fenced code blocks."""
    sections = []
    cur_heading = ""
    cur_lines = []
    in_fence = False

    for line in body.splitlines():
        stripped = line.strip()
        if stripped.startswith("```"):
            in_fence = not in_fence
            cur_lines.append(line)
            continue
        if (not in_fence) and re.match(r"^#{1,3}\s+", line):
            if cur_lines:
                txt = "\n".join(cur_lines).strip()
                if txt:
                    sections.append((cur_heading, txt))
            cur_heading = re.sub(r"^#{1,3}\s+", "", line).strip()
            cur_lines = [line]
        else:
            cur_lines.append(line)

    if cur_lines:
        txt = "\n".join(cur_lines).strip()
        if txt:
            sections.append((cur_heading, txt))
    return sections


def split_oversized_section(heading, text, max_chars=MAX_CHUNK_CHARS):
    """Split oversized section at blank-line block boundaries while keeping code fences/tables intact."""
    if len(text) <= max_chars:
        return [(heading, text)]

    blocks = []
    cur_block = []
    in_fence = False
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("```"):
            in_fence = not in_fence
            cur_block.append(line)
            continue
        if (not in_fence) and (not s) and cur_block:
            # Do not split inside markdown table rows
            if cur_block[-1].lstrip().startswith("|"):
                cur_block.append(line)
            else:
                blocks.append("\n".join(cur_block).strip())
                cur_block = []
        else:
            cur_block.append(line)
    if cur_block:
        blocks.append("\n".join(cur_block).strip())

    chunks = []
    acc = []
    acc_len = 0
    part_idx = 1
    for blk in blocks:
        if acc and (acc_len + len(blk) + 2 > max_chars):
            chunks.append((f"{heading} (part {part_idx})" if part_idx > 1 else heading, "\n\n".join(acc)))
            part_idx += 1
            acc = [blk]
            acc_len = len(blk)
        else:
            acc.append(blk)
            acc_len += len(blk) + 2
    if acc:
        chunks.append((f"{heading} (part {part_idx})" if part_idx > 1 else heading, "\n\n".join(acc)))
    return chunks


def main():
    md_files = sorted(glob.glob(os.path.join(DOCS_DIR, "*.md")))
    if not md_files:
        sys.stderr.write("No markdown files found in %s\n" % DOCS_DIR)
        return 1

    all_chunks = []
    domain_counts = {}
    for path in md_files:
        with open(path, "r", encoding="utf-8") as f:
            raw = f.read()
        meta, body = parse_frontmatter(raw)
        doc_id = meta.get("doc_id") or os.path.splitext(os.path.basename(path))[0]
        title = meta.get("title") or doc_id
        domain = meta.get("domain") or "general"
        domain_counts[domain] = domain_counts.get(domain, 0) + 1

        sections = split_sections_safe(body)
        seq = 0
        for heading, sec_text in sections:
            # Skip standalone top H1 if it's just the title with no content
            lines_nonempty = [ln for ln in sec_text.splitlines() if ln.strip()]
            if len(lines_nonempty) == 1 and lines_nonempty[0].startswith("# "):
                continue
            for sub_heading, chunk_text in split_oversized_section(heading, sec_text):
                seq += 1
                chunk_id = "%s#%02d" % (doc_id, seq)
                full_text = "[%s | %s]\n%s" % (title, sub_heading or "Overview", chunk_text)
                all_chunks.append({
                    "chunk_id": chunk_id,
                    "doc_id": doc_id,
                    "title": title,
                    "section": sub_heading,
                    "domain": domain,
                    "intent": meta.get("intent", []),
                    "tables": meta.get("tables", []),
                    "bug_ids": meta.get("bug_ids", []),
                    "components": meta.get("components", []),
                    "risk_level": meta.get("risk_level", "readonly"),
                    "source_file": os.path.relpath(path, KIT_ROOT),
                    "char_len": len(full_text),
                    "text": full_text,
                })

    with open(OUT_JSONL, "w", encoding="utf-8") as f:
        for ch in all_chunks:
            f.write(json.dumps(ch, ensure_ascii=False) + "\n")

    manifest = {
        "doc_count": len(md_files),
        "chunk_count": len(all_chunks),
        "domains": domain_counts,
        "max_chunk_chars": max((c["char_len"] for c in all_chunks), default=0),
        "avg_chunk_chars": round(sum(c["char_len"] for c in all_chunks) / float(len(all_chunks)), 1) if all_chunks else 0,
    }
    with open(OUT_MANIFEST, "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)

    print("Built %d chunks from %d docs (avg=%.1f chars, max=%d chars)" % (
        manifest["chunk_count"], manifest["doc_count"], manifest["avg_chunk_chars"], manifest["max_chunk_chars"]
    ))
    return 0


if __name__ == "__main__":
    sys.exit(main())
