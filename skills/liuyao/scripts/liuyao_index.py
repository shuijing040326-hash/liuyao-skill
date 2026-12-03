#!/usr/bin/env python3
"""
六爻三库索引：从 markdown / json 重建 sqlite（含 FTS5 全文检索）。

设计：markdown 是唯一真源，本脚本只生成索引 index.db，可随时删掉重建。

用法：
  python3 liuyao_index.py rebuild     # 全量重建
  python3 liuyao_index.py search 空亡 月破  # 全文检索
"""

from __future__ import annotations

import json
import os
import re
import sqlite3
import sys
from datetime import datetime

SCHEMA = """
PRAGMA journal_mode=WAL;

CREATE TABLE IF NOT EXISTS hexagram (
    name TEXT PRIMARY KEY,
    binary TEXT,
    gong TEXT,
    guaci TEXT
);

CREATE TABLE IF NOT EXISTS doc (
    path TEXT PRIMARY KEY,
    kind TEXT,            -- canon | lesson | case
    title TEXT,
    body TEXT,
    meta TEXT,            -- json
    updated TEXT
);

-- 中文按字切分后再入索引（unicode61 不切 CJK，整句会变成一个 token）
CREATE VIRTUAL TABLE IF NOT EXISTS doc_fts USING fts5(
    title_seg, body_seg, kind UNINDEXED, path UNINDEXED, tokenize='unicode61'
);

CREATE TABLE IF NOT EXISTS case_meta (
    id TEXT PRIMARY KEY,
    asked_at TEXT,
    question TEXT,
    category TEXT,
    ben_gua TEXT,
    bian_gua TEXT,
    moving TEXT,
    day_gz TEXT,
    month_zhi TEXT,
    status TEXT,
    outcome TEXT,
    outcome_type TEXT,
    path TEXT
);

CREATE TABLE IF NOT EXISTS lesson_meta (
    id TEXT PRIMARY KEY,
    title TEXT,
    scope TEXT,          -- 适用条件
    confidence TEXT,     -- 单例观察 | 多例重复 | 已确认
    status TEXT,         -- draft | confirmed | retired
    source_cases TEXT,
    path TEXT
);
"""

FM_RE = re.compile(r"^---\n(.*?)\n---\n", re.S)
CJK_RE = re.compile(r"[\u3400-\u9fff\uf900-\ufaff]")


def segment(text: str) -> str:
    """把 CJK 字符逐个拆开，其余保持原样，便于 unicode61 建索引。"""
    out = []
    for ch in text:
        if CJK_RE.match(ch):
            out.append(" ")
            out.append(ch)
            out.append(" ")
        else:
            out.append(ch)
    return re.sub(r"\s+", " ", "".join(out)).strip()


def parse_frontmatter(text: str) -> tuple:
    m = FM_RE.match(text)
    if not m:
        return {}, text
    raw = m.group(1)
    meta = {}
    for line in raw.splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if ":" not in line:
            continue
        k, v = line.split(":", 1)
        k, v = k.strip(), v.strip()
        if v in ("null", ""):
            meta[k] = None
        elif v.startswith("[") or v.startswith("{"):
            try:
                meta[k] = json.loads(v)
            except json.JSONDecodeError:
                meta[k] = v
        else:
            if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
                v = v[1:-1]
                if v.startswith('"') or v.startswith("'"):
                    v = v[1:-1]
            meta[k] = v
    return meta, text[m.end():]


def iter_md(root: str, sub: str):
    d = os.path.join(root, sub)
    if not os.path.isdir(d):
        return
    for name in sorted(os.listdir(d)):
        if name.endswith(".md"):
            yield os.path.join(d, name)


def iter_canon_text(root: str, sub: str):
    """canon 下的 .txt 长文（古籍原文），按章切段入索引。"""
    d = os.path.join(root, sub)
    if not os.path.isdir(d):
        return
    for name in sorted(os.listdir(d)):
        if name.endswith(".txt"):
            yield os.path.join(d, name)


CHAP_SPLIT = re.compile(r"\n(#{1,2} .+)\n")


def split_chapters(text: str) -> list:
    """按 # / ## 标题切分；返回 [(标题, 正文)]。"""
    parts = CHAP_SPLIT.split(text)
    if len(parts) == 1:
        return [("", text)]
    out = []
    # parts: [前言, 标题1, 正文1, 标题2, 正文2, ...]
    if parts[0].strip():
        out.append(("前言", parts[0]))
    for i in range(1, len(parts) - 1, 2):
        title = parts[i].lstrip("#").strip()
        out.append((title, parts[i + 1]))
    return out


def first_heading(body: str) -> str:
    for line in body.splitlines():
        if line.startswith("# "):
            return line[2:].strip()
    return ""


def rebuild(root: str, verbose: bool = False) -> dict:
    db = os.path.join(root, "index.db")
    tmp = db + ".tmp"
    if os.path.exists(tmp):
        os.remove(tmp)
    con = sqlite3.connect(tmp)
    con.executescript(SCHEMA)

    counts = {"hexagram": 0, "canon": 0, "case": 0, "lesson": 0}

    # 1. 64 卦
    gp = os.path.join(root, "canon", "guaci.json")
    if os.path.exists(gp):
        import liuyao_core as C
        with open(gp, encoding="utf-8") as f:
            table = json.load(f)
        for name, text in table.items():
            # 反查卦码
            binary = next((b for b, n in C.GUA64.items() if n == name), "")
            gong = ""
            if binary:
                gong = C.gua_gong_and_shi(binary)[0]
            con.execute("INSERT OR REPLACE INTO hexagram VALUES (?,?,?,?)",
                        (name, binary, gong, text))
            con.execute("INSERT INTO doc VALUES (?,?,?,?,?,?)",
                        (f"canon/guaci/{name}", "canon", name, text,
                         json.dumps({"binary": binary, "gong": gong}, ensure_ascii=False),
                         datetime.now().isoformat(timespec="seconds")))
            counts["hexagram"] += 1

    # 2. canon 其它 md（古籍摘录、结构化要点）
    for path in iter_md(root, "canon"):
        with open(path, encoding="utf-8") as f:
            raw = f.read()
        meta, body = parse_frontmatter(raw)
        rel = os.path.relpath(path, root)
        title = meta.get("title") or first_heading(body) or os.path.basename(path)
        con.execute("INSERT OR REPLACE INTO doc VALUES (?,?,?,?,?,?)",
                    (rel, "canon", title, body, json.dumps(meta, ensure_ascii=False),
                     datetime.now().isoformat(timespec="seconds")))
        counts["canon"] += 1

    # 2b. canon 下 .txt 长文（古籍全文）：按章切成多条 doc
    for path in iter_canon_text(root, "canon/raw"):
        with open(path, encoding="utf-8") as f:
            raw = f.read()
        book = os.path.splitext(os.path.basename(path))[0]
        for idx, (title, body) in enumerate(split_chapters(raw)):
            if not body.strip():
                continue
            rel = f"canon/raw/{book}#{idx:03d}"
            con.execute("INSERT OR REPLACE INTO doc VALUES (?,?,?,?,?,?)",
                        (rel, "canon", f"{book}／{title}", body,
                         json.dumps({"book": book, "chapter": title},
                                    ensure_ascii=False),
                         datetime.now().isoformat(timespec="seconds")))
            counts["canon"] += 1

    # 3. 案例
    for path in iter_md(root, "cases"):
        with open(path, encoding="utf-8") as f:
            raw = f.read()
        meta, body = parse_frontmatter(raw)
        rel = os.path.relpath(path, root)
        title = meta.get("question") or os.path.basename(path)
        con.execute("INSERT OR REPLACE INTO doc VALUES (?,?,?,?,?,?)",
                    (rel, "case", title, body, json.dumps(meta, ensure_ascii=False),
                     datetime.now().isoformat(timespec="seconds")))
        con.execute("INSERT OR REPLACE INTO case_meta "
                    "(id, asked_at, question, category, ben_gua, bian_gua, moving,"
                    " day_gz, month_zhi, status, outcome, outcome_type, path) "
                    "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", (
                        meta.get("id") or os.path.basename(path),
                        meta.get("asked_at"), meta.get("question"), meta.get("category"),
                        meta.get("ben_gua"), meta.get("bian_gua"),
                        json.dumps(meta.get("values"), ensure_ascii=False),
                        meta.get("day_gz"), meta.get("month_zhi"),
                        meta.get("status"), meta.get("outcome"), meta.get("outcome_type"),
                        rel))
        counts["case"] += 1

    # 4. 经验
    for path in iter_md(root, "lessons"):
        with open(path, encoding="utf-8") as f:
            raw = f.read()
        meta, body = parse_frontmatter(raw)
        rel = os.path.relpath(path, root)
        title = meta.get("title") or first_heading(body) or os.path.basename(path)
        con.execute("INSERT OR REPLACE INTO doc VALUES (?,?,?,?,?,?)",
                    (rel, "lesson", title, body, json.dumps(meta, ensure_ascii=False),
                     datetime.now().isoformat(timespec="seconds")))
        con.execute("INSERT OR REPLACE INTO lesson_meta "
                    "(id, title, scope, confidence, status, source_cases, path) "
                    "VALUES (?,?,?,?,?,?,?)", (
            meta.get("id") or os.path.basename(path), title,
            meta.get("scope"), meta.get("confidence"), meta.get("status"),
            json.dumps(meta.get("source_cases"), ensure_ascii=False), rel))
        counts["lesson"] += 1

    # FTS 重建
    con.execute("DELETE FROM doc_fts")
    for path, kind, title, body in con.execute(
            "SELECT path, kind, title, body FROM doc").fetchall():
        con.execute("INSERT INTO doc_fts(title_seg, body_seg, kind, path) "
                    "VALUES (?,?,?,?)",
                    (segment(title or ""), segment(body or ""), kind, path))
    con.commit()
    con.close()

    if os.path.exists(db):
        os.remove(db)
    os.replace(tmp, db)

    if verbose:
        print("索引重建完成：", json.dumps(counts, ensure_ascii=False))
    return counts


def _fts_query(query: str) -> str:
    """构造 FTS 查询：CJK 词加引号成短语（字间空格 = 相邻），多词 AND。"""
    parts = []
    for term in query.split():
        if any(CJK_RE.match(c) for c in term):
            seg = " ".join(c for c in term if CJK_RE.match(c))
            parts.append(f'"{seg}"' if seg else "")
        else:
            parts.append(term.replace('"', ""))
    return " AND ".join(p for p in parts if p)


def _snippet(body: str, query: str, width: int = 40) -> str:
    needles = [t for t in query.split() if t]
    for n in needles:
        i = body.find(n)
        if i >= 0:
            start = max(0, i - width // 2)
            end = min(len(body), i + len(n) + width // 2)
            return ("…" if start else "") + body[start:end].replace("\n", " ") \
                   + ("…" if end < len(body) else "")
    return body[:width].replace("\n", " ")


def search(root: str, query: str, limit: int = 10) -> list:
    db = os.path.join(root, "index.db")
    if not os.path.exists(db):
        return []
    con = sqlite3.connect(db)
    q = _fts_query(query)
    if not q:
        con.close()
        return []
    try:
        rows = con.execute(
            "SELECT d.kind, d.path, d.title, d.body FROM doc_fts "
            "JOIN doc d ON d.path = doc_fts.path "
            "WHERE doc_fts MATCH ? ORDER BY rank LIMIT ?", (q, limit)).fetchall()
    except sqlite3.OperationalError as e:
        rows = []
    finally:
        con.close()
    return [(kind, path, title, _snippet(body, query))
            for kind, path, title, body in rows]


def main(argv=None):
    argv = argv or sys.argv[1:]
    root = os.environ.get("LIUYAO_DATA") or os.path.normpath(os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "data", "liuyao"))
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    if not argv or argv[0] in ("rebuild", "index"):
        rebuild(root, verbose=True)
        return 0
    if argv[0] == "search":
        for kind, path, title, snip in search(root, " ".join(argv[1:])):
            print(f"[{kind}] {title}\n  {snip}\n  {path}")
        return 0
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main())
