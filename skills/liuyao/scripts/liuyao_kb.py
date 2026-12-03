#!/usr/bin/env python3
"""
六爻知识库操作：案例回填、经验入库、未结案清单。

用法：
  # 列未结案
  python3 liuyao_kb.py open

  # 回填应验（写入案例 md 的「应验回填」表并改 status）
  python3 liuyao_kb.py close <case_id> \
      --outcome-type 应验 --outcome "货款 12/20 到账，比说的迟了两天" \
      --due "2026-12-20" --review "用神妻财临月建日辰生，应期取值日..."

  # 经验草稿（默认 status: draft，必须用户确认后才 confirm）
  python3 liuyao_kb.py lesson-new --title "..." --scope "..." \
      --confidence 单例观察 --cases <case_id>[,<case_id>] --body "..."
  python3 liuyao_kb.py lesson-confirm <lesson_id>
  python3 liuyao_kb.py lesson-list
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

DATA_DIR = os.environ.get("LIUYAO_DATA") or os.path.normpath(
    os.path.join(HERE, "..", "..", "..", "data", "liuyao"))

OUTCOME_TYPES = ("应验", "部分应验", "不应验", "未应验期")

FM_RE = re.compile(r"^---\n(.*?)\n---\n", re.S)


def read_case(path: str) -> tuple:
    with open(path, encoding="utf-8") as f:
        raw = f.read()
    m = FM_RE.match(raw)
    if not m:
        raise ValueError(f"案例缺少 frontmatter：{path}")
    meta = {}
    for line in m.group(1).splitlines():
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
            meta[k] = v
    return meta, raw[m.end():], raw


def find_case(case_id: str) -> str:
    d = os.path.join(DATA_DIR, "cases")
    for name in os.listdir(d):
        if not name.endswith(".md"):
            continue
        if case_id in name:
            return os.path.join(d, name)
    raise FileNotFoundError(f"找不到案例：{case_id}")


def cmd_open(args):
    d = os.path.join(DATA_DIR, "cases")
    rows = []
    for name in sorted(os.listdir(d)):
        if not name.endswith(".md"):
            continue
        meta, _body, _raw = read_case(os.path.join(d, name))
        if meta.get("status") != "closed":
            rows.append((meta.get("id") or name, meta.get("asked_at") or "",
                         meta.get("category") or "-", meta.get("question") or "-",
                         meta.get("ben_gua") or "-"))
    if not rows:
        print("没有未结案案例。")
        return 0
    print(f"未结案 {len(rows)} 个：")
    for r in rows:
        print(f"  {r[0]}  {r[1]}  [{r[2]}] {r[3]}  ({r[4]})")
    return 0


def cmd_close(args):
    path = find_case(args.case_id)
    meta, body, _raw = read_case(path)
    if args.outcome_type not in OUTCOME_TYPES:
        raise ValueError(f"--outcome-type 必须是 {OUTCOME_TYPES}")

    meta["status"] = "closed"
    meta["outcome_type"] = args.outcome_type
    meta["outcome"] = args.outcome
    meta["outcome_due"] = args.due
    meta["closed_at"] = datetime.now().isoformat(timespec="seconds")

    # 重写 frontmatter
    lines = ["---"]
    for k, v in meta.items():
        if v is None:
            lines.append(f"{k}: null")
        elif isinstance(v, (list, dict)):
            lines.append(f"{k}: {json.dumps(v, ensure_ascii=False)}")
        else:
            s = str(v)
            if any(c in s for c in ':#"\'[]{}\n') or s.strip() != s:
                lines.append(f"{k}: {json.dumps(s, ensure_ascii=False)}")
            else:
                lines.append(f"{k}: {s}")
    lines.append("---")

    # 替换「应验回填」表
    new_table = (
        "\n\n## 应验回填\n\n| 项 | 内容 |\n|---|---|\n"
        f"| 实际结果 | {args.outcome} |\n"
        f"| 应验程度 | {args.outcome_type} |\n"
        f"| 应期实到 | {args.due or '—'} |\n"
        f"| 复盘 | {args.review or '—'} |\n"
    )
    idx = body.find("## 应验回填")
    if idx >= 0:
        body = body[:idx].rstrip() + new_table
    else:
        body = body.rstrip() + new_table

    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + body)

    print(f"已回填：{path}")
    print(f"  status=closed outcome_type={args.outcome_type}")
    from liuyao_index import rebuild
    rebuild(DATA_DIR, verbose=True)
    return 0


def cmd_lesson_new(args):
    if args.confidence not in ("单例观察", "多例重复", "已确认"):
        raise ValueError("--confidence 必须是 单例观察/多例重复/已确认")
    cases = [c.strip() for c in (args.cases or "").split(",") if c.strip()]
    if not cases:
        raise ValueError("经验必须挂已结案案例：--cases <case_id>")
    for c in cases:
        p = find_case(c)
        meta, _b, _r = read_case(p)
        if meta.get("status") != "closed":
            raise ValueError(f"案例 {c} 尚未结案回填，不能作为经验来源")

    lid = datetime.now().strftime("%Y%m%d-%H%M%S")
    slug = re.sub(r"[^\w一-龥]+", "-", args.title)[:40].strip("-")
    path = os.path.join(DATA_DIR, "lessons", f"{lid}-{slug}.md")
    with open(path, "w", encoding="utf-8") as f:
        f.write("---\n")
        f.write(f"id: {lid}\n")
        f.write(f"title: {json.dumps(args.title, ensure_ascii=False)}\n")
        f.write(f"scope: {json.dumps(args.scope, ensure_ascii=False)}\n")
        f.write(f"confidence: {args.confidence}\n")
        f.write("status: draft\n")
        f.write(f"source_cases: {json.dumps(cases, ensure_ascii=False)}\n")
        f.write(f"created: {datetime.now().isoformat(timespec='seconds')}\n")
        f.write("---\n\n")
        f.write(f"# {args.title}\n\n")
        f.write(f"**适用条件**：{args.scope}\n\n")
        f.write(f"**置信度**：{args.confidence}\n\n")
        f.write(f"**来源案例**：{', '.join(cases)}\n\n")
        f.write("## 经验\n\n")
        f.write(args.body.strip() + "\n")
    print(f"经验草稿已写：{path}")
    print("状态 draft —— 需用户确认后执行 lesson-confirm 才入主表。")
    return 0


def cmd_lesson_confirm(args):
    d = os.path.join(DATA_DIR, "lessons")
    for name in os.listdir(d):
        if not name.endswith(".md") or args.lesson_id not in name:
            continue
        path = os.path.join(d, name)
        with open(path, encoding="utf-8") as f:
            raw = f.read()
        if "status: draft" not in raw:
            print(f"{name} 不是 draft，跳过")
            continue
        raw = raw.replace("status: draft", "status: confirmed", 1)
        raw = raw.replace("**状态**：draft", "**状态**：confirmed")
        with open(path, "w", encoding="utf-8") as f:
            f.write(raw)
        print(f"已确认：{path}")
        from liuyao_index import rebuild
        rebuild(DATA_DIR, verbose=True)
        return 0
    raise FileNotFoundError(f"找不到经验：{args.lesson_id}")


def cmd_lesson_list(args):
    d = os.path.join(DATA_DIR, "lessons")
    n = 0
    for name in sorted(os.listdir(d)):
        if not name.endswith(".md"):
            continue
        meta, _b, _r = read_case(os.path.join(d, name))
        print(f"  [{meta.get('status')}/{meta.get('confidence')}] "
              f"{meta.get('title')}  ← {meta.get('source_cases')}")
        n += 1
    if not n:
        print("经验库为空。")
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(description="六爻知识库操作")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("open", help="列未结案案例")
    s.set_defaults(func=cmd_open)

    s = sub.add_parser("close", help="回填应验")
    s.add_argument("case_id")
    s.add_argument("--outcome-type", required=True, choices=OUTCOME_TYPES)
    s.add_argument("--outcome", required=True)
    s.add_argument("--due", default="")
    s.add_argument("--review", default="")
    s.set_defaults(func=cmd_close)

    s = sub.add_parser("lesson-new", help="写经验草稿")
    s.add_argument("--title", required=True)
    s.add_argument("--scope", required=True)
    s.add_argument("--confidence", default="单例观察")
    s.add_argument("--cases", required=True)
    s.add_argument("--body", required=True)
    s.set_defaults(func=cmd_lesson_new)

    s = sub.add_parser("lesson-confirm", help="确认经验")
    s.add_argument("lesson_id")
    s.set_defaults(func=cmd_lesson_confirm)

    s = sub.add_parser("lesson-list", help="列经验")
    s.set_defaults(func=cmd_lesson_list)

    args = p.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
