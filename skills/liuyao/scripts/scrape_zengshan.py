#!/usr/bin/env python3
"""
抓取识典古籍《增删卜易》正文（公版，清康熙二十九年成书）。

策略：从卷一页出发，沿「下一篇」链接顺序遍历全部章节（侧栏只显示窗口，
不能靠目录页一次性拿全）。

用法：
  python3 scrape_zengshan.py --out <dir> [--start <chapterId>] [--max N]

只抓正文段落，保留文字、丢弃图片与导航。不绕过任何反爬机制。
"""

import argparse
import html
import json
import os
import re
import sys
import time
import urllib.request

BOOK = "XYXZSBY"
BASE = "https://www.shidianguji.com/book/%s/chapter/%s" % (BOOK, "{cid}")
START = "1lfn5zr93jw27"  # 序
UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")

TAG_RE = re.compile(r"<[^>]+>")
ANCHOR_RE = re.compile(
    r'<a[^>]+href="/book/%s/chapter/([a-z0-9]+)"[^>]*>(.*?)</a>' % BOOK, re.S)
PARA_RE = re.compile(r"<p[^>]*>(.*?)</p>", re.S)
SKIP = {"上一篇", "下一篇", "目录", "注释", "译文", "展开", "收起", "上一页", "下一页"}


def fetch(url: str, timeout: int = 30) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": UA,
                                               "Accept-Language": "zh-CN"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", errors="ignore")


def anchors(page: str) -> list:
    out = []
    for m in ANCHOR_RE.finditer(page):
        cid = m.group(1)
        title = html.unescape(TAG_RE.sub("", m.group(2))).strip()
        out.append((cid, title))
    return out


def next_id(page: str) -> str | None:
    for cid, title in anchors(page):
        if title == "下一篇":
            return cid
    return None


def title_for(page: str, cid: str) -> str:
    for c, t in anchors(page):
        if c == cid and t not in SKIP:
            return t
    return ""


def extract_body(page: str) -> list:
    paras = []
    for m in PARA_RE.finditer(page):
        raw = re.sub(r"<img[^>]*>", "", m.group(1))
        text = html.unescape(TAG_RE.sub("", raw))
        text = re.sub(r"\s+", " ", text).strip()
        if len(text) < 2 or text in SKIP:
            continue
        paras.append(text)
    return paras


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.normpath(os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "data", "liuyao", "canon", "raw")))
    ap.add_argument("--start", default=START)
    ap.add_argument("--max", type=int, default=0)
    ap.add_argument("--sleep", type=float, default=1.0)
    args = ap.parse_args()

    os.makedirs(args.out, exist_ok=True)
    cid, seen, parts, meta = args.start, set(), [], []
    n = 0
    while cid and cid not in seen:
        if args.max and n >= args.max:
            break
        seen.add(cid)
        n += 1
        try:
            page = fetch(BASE.format(cid=cid))
        except Exception as e:  # noqa: BLE001
            print(f"[{n}] {cid} 抓取失败：{e}", file=sys.stderr)
            break
        title = title_for(page, cid) or f"章节#{cid}"
        paras = extract_body(page)
        if paras:
            parts.append(f"\n\n## {title}\n\n" + "\n\n".join(paras))
        meta.append({"id": cid, "title": title, "paras": len(paras),
                     "chars": sum(len(p) for p in paras)})
        print(f"[{n}] {title} — {len(paras)} 段 / {sum(len(p) for p in paras)} 字",
              file=sys.stderr)
        cid = next_id(page)
        if cid:
            time.sleep(args.sleep)

    text = "".join(parts)
    dst = os.path.join(args.out, "zengshan-buyi.txt")
    with open(dst, "w", encoding="utf-8") as f:
        f.write(text.lstrip("\n"))
    with open(os.path.join(args.out, "zengshan-buyi.toc.json"), "w",
              encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=1)

    hanzi = sum(1 for c in text if "\u4e00" <= c <= "\u9fff")
    print(f"\n写入 {dst}\n章节 {len(meta)}，汉字 {hanzi}", file=sys.stderr)
    print(f"目录 {os.path.join(args.out, 'zengshan-buyi.toc.json')}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
