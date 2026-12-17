#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Zero-dependency Hybrid RAG Retriever for DSMC V3.8.1 Agent Kit (Python 3.6+ stdlib only).
Combines BM25 (CJK unigrams/bigrams + code/SQL identifiers) with exact metadata boosting,
plus direct lookup into schema_catalog.json (--schema) and codebase_service_table_index.json (--service).

Usage:
  python3 tools/rag_search.py "DSCG 单字段确认转圈"
  python3 tools/rag_search.py "防重复纳管" --domain code_logic --top-k 4
  python3 tools/rag_search.py --schema tas_scan_task_field
  python3 tools/rag_search.py --service dsmc-dasb-server
"""

import argparse
import json
import math
import os
import re
import sys
from collections import Counter

KIT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CHUNKS_PATH = os.path.join(KIT_ROOT, "rag_kb", "chunks.jsonl")
SCHEMA_PATH = os.path.join(KIT_ROOT, "rag_kb", "schema_catalog.json")
CODEBASE_PATH = os.path.join(KIT_ROOT, "rag_kb", "codebase_service_table_index.json")

_IDENT_RE = re.compile(r"[A-Za-z0-9_.\-/]+")
_CJK_SEQ_RE = re.compile(r"[\u4e00-\u9fff]+")


def tokenize(text):
    if not text:
        return []
    tokens = []
    # Alphanumeric / underscore / hyphen identifiers (lowercased + subparts)
    for m in _IDENT_RE.finditer(text.lower()):
        tok = m.group(0).strip(".-_/")
        if not tok:
            continue
        tokens.append(tok)
        if "_" in tok or "-" in tok or "." in tok:
            for sub in re.split(r"[_\-./]+", tok):
                if len(sub) >= 2:
                    tokens.append(sub)
    # CJK unigrams + bigrams
    for m in _CJK_SEQ_RE.finditer(text):
        seg = m.group(0)
        for ch in seg:
            tokens.append(ch)
        for i in range(len(seg) - 1):
            tokens.append(seg[i : i + 2])
    return tokens


def load_chunks():
    chunks = []
    with open(CHUNKS_PATH, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                chunks.append(json.loads(line))
    return chunks


def search_chunks(query, domain=None, intent=None, table=None, top_k=5):
    chunks = load_chunks()
    filtered = []
    for ch in chunks:
        if domain and ch.get("domain") != domain:
            continue
        if intent and intent not in (ch.get("intent") or []):
            continue
        if table:
            t_low = table.lower()
            tbl_list = [x.lower() for x in (ch.get("tables") or [])]
            if (t_low not in tbl_list) and (t_low not in ch["text"].lower()):
                continue
        filtered.append(ch)

    if not filtered:
        return []

    docs_tokens = [tokenize(ch["text"]) for ch in filtered]
    doc_lens = [len(t) for t in docs_tokens]
    avgdl = sum(doc_lens) / float(len(doc_lens)) if doc_lens else 1.0
    N = len(filtered)

    df = Counter()
    tfs = []
    for toks in docs_tokens:
        c = Counter(toks)
        tfs.append(c)
        for w in c.keys():
            df[w] += 1

    q_tokens = tokenize(query)
    q_upper_idents = set(re.findall(r"[A-Za-z0-9_.\-]{3,}", query.upper()))

    k1, b = 1.5, 0.75
    scored = []
    for idx, ch in enumerate(filtered):
        score = 0.0
        dl = doc_lens[idx]
        tf_map = tfs[idx]
        for qt in q_tokens:
            n_q = df.get(qt, 0)
            if n_q == 0:
                continue
            idf = math.log((N - n_q + 0.5) / (n_q + 0.5) + 1.0)
            f = tf_map.get(qt, 0)
            if f > 0:
                score += idf * (f * (k1 + 1.0)) / (f + k1 * (1.0 - b + b * dl / avgdl))

        # Exact metadata & identifier boost (critical for BUG-xx, table names, script names)
        meta_idents = set()
        for field in ("tables", "bug_ids", "components"):
            for item in ch.get(field) or []:
                meta_idents.add(item.upper())
        for qi in q_upper_idents:
            if qi in meta_idents:
                score += 6.0
            elif qi in ch["title"].upper() or qi in ch["section"].upper():
                score += 3.5

        if score > 0:
            scored.append((score, ch))

    scored.sort(key=lambda x: x[0], reverse=True)
    return [{"score": round(s, 3), **ch} for s, ch in scored[:top_k]]


def lookup_schema(table_query):
    with open(SCHEMA_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)
    q = table_query.lower().strip()
    exact = [t for t in data["tables"] if t["table"] == q or f"{t['schema']}.{t['table']}" == q]
    if exact:
        return exact
    partial = [t for t in data["tables"] if q in t["table"] or q in (t.get("comment") or "").lower()]
    return partial[:10]


def lookup_service(service_query):
    with open(CODEBASE_PATH, "r", encoding="utf-8") as f:
        cb = json.load(f)
    q = service_query.lower().strip()
    if q in cb:
        return {q: cb[q]}
    return {k: v for k, v in cb.items() if q in k.lower()}


def main():
    parser = argparse.ArgumentParser(description="DSMC V3.8.1 Zero-Dependency Hybrid RAG Retriever")
    parser.add_argument("query", nargs="?", default="", help="Natural language or keyword query")
    parser.add_argument("--domain", default="", help="Filter by domain: architecture|ops|troubleshooting|sql|code_logic")
    parser.add_argument("--intent", default="", help="Filter by intent tag")
    parser.add_argument("--table", default="", help="Filter chunks mentioning a table name")
    parser.add_argument("--top-k", type=int, default=5, help="Number of chunks to return (default 5)")
    parser.add_argument("--schema", default="", help="Lookup exact/fuzzy table schema in schema_catalog.json")
    parser.add_argument("--service", default="", help="Lookup service metadata in codebase_service_table_index.json")
    parser.add_argument("--json", action="store_true", help="Output JSON")
    args = parser.parse_args()

    if args.schema:
        res = lookup_schema(args.schema)
        if args.json:
            print(json.dumps(res, ensure_ascii=False, indent=2))
            return 0
        if not res:
            print("No table matched: %s" % args.schema)
            return 1
        for t in res:
            print("=== [%s] %s.%s (%d cols) ===" % (t["db_type"], t["schema"], t["table"], len(t["columns"])))
            if t.get("comment"):
                print("Comment:", t["comment"])
            if t.get("partition_by"):
                print("PARTITION BY:", t["partition_by"])
            if t.get("order_by"):
                print("ORDER BY:", t["order_by"])
            if t.get("services_write"):
                print("Write services:", ", ".join(t["services_write"]))
            if t.get("services_read"):
                print("Read services:", ", ".join(t["services_read"]))
            for c in t["columns"]:
                cmt = (" -- " + c["comment"]) if c.get("comment") else ""
                print("  - %s %s%s" % (c["name"], c["type"], cmt))
        return 0

    if args.service:
        res = lookup_service(args.service)
        if args.json:
            print(json.dumps(res, ensure_ascii=False, indent=2))
            return 0
        if not res:
            print("No service matched: %s" % args.service)
            return 1
        for svc, info in res.items():
            print("=== Service: %s ===" % svc)
            print("Java files: %d | XML mappers: %d" % (info.get("java_files", 0), info.get("xml_mappers", 0)))
            print("Write tables (%d): %s" % (len(info.get("xml_tables_write", [])), ", ".join(info.get("xml_tables_write", [])[:30])))
            print("Read tables  (%d): %s" % (len(info.get("xml_tables_read", [])), ", ".join(info.get("xml_tables_read", [])[:30])))
            if info.get("xxl_jobs"):
                print("XXL-Jobs:", ", ".join(info["xxl_jobs"]))
            if info.get("feign_clients"):
                print("Feign clients:", ", ".join(info["feign_clients"]))
            if info.get("kafka_listeners") or info.get("kafka_sends"):
                print("Kafka listeners:", info.get("kafka_listeners"), "| sends:", info.get("kafka_sends"))
        return 0

    if not args.query:
        parser.print_help()
        return 1

    hits = search_chunks(args.query, domain=args.domain or None, intent=args.intent or None, table=args.table or None, top_k=args.top_k)
    if args.json:
        print(json.dumps(hits, ensure_ascii=False, indent=2))
        return 0
    if not hits:
        print("No matching chunks found.")
        return 1
    for i, h in enumerate(hits, 1):
        print("\n--- Hit #%d | score=%.3f | %s (%s) | bugs=%s | tables=%s ---" % (
            i, h["score"], h["chunk_id"], h["domain"], h.get("bug_ids"), h.get("tables")
        ))
        print(h["text"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
