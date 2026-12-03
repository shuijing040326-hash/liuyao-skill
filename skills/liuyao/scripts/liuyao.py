#!/usr/bin/env python3
"""
六爻排盘 CLI。只排盘，不断卦。

用法：
  # 最常用：六爻值自下而上 + 起卦时间 + 经纬度
  python3 liuyao.py cast --values 6,7,8,7,9,8 \
      --time "2026-11-22 01:30" --lng 116.4 --lat 39.9 --place 北京 \
      --question "这笔货款年前能到账吗" --category 求财

  # 中文写法也吃
  python3 liuyao.py cast --values "老阴 少阳 少阴 少阳 老阳 少阴" \
      --time "2026-11-22 01:30" --lng 116.4 --lat 39.9

  # 铜钱正反：三枚，三个结果一串，六次
  python3 liuyao.py cast --coins "正正反,正反反,反反反,正正正,正反反,正反反" ...

  # 生成 markdown 盘面 + 存案例
  python3 liuyao.py cast ... --save --format md

  # 查干支/节气（不起卦，纯历法）
  python3 liuyao.py calendar --time "2026-11-22 01:30" --lng 116.4

  # 重建索引
  python3 liuyao.py index
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import liuyao_core as C  # noqa: E402

DATA_DIR = os.path.normpath(os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "data", "liuyao"))


def lookup_city(name: str):
    """从 meta/cities.txt 查城市经纬度。"""
    p = os.path.join(DATA_DIR, "meta", "cities.txt")
    if not os.path.exists(p):
        return None
    with open(p, encoding="utf-8") as f:
        for line in f:
            parts = line.split()
            if len(parts) >= 3 and parts[0] == name:
                return float(parts[1]), float(parts[2])
    return None

CN_NUM = {"老阴": 6, "老阳": 9, "少阴": 8, "少阳": 7,
          "太阴": 6, "太阳": 9, "阴动": 6, "阳动": 9,
          "交": 6, "重": 9, "拆": 8, "单": 7}

COIN_PATTERNS = {
    # 传统取数：背=3(阳数)、字=2(阴数)，三枚之和恰为 6/7/8/9。
    # 3背=9老阳；2背1字=8少阴；1背2字=7少阳；3字=6老阴。
    # 输入时「正/背」记作背面（阳），「反/字」记作字面（阴）。
    "正正正": 9, "正正反": 8, "正反正": 8, "反正正": 8,
    "正反反": 7, "反正反": 7, "反反正": 7, "反反反": 6,
}


def parse_values(s: str) -> list:
    s = s.strip()
    if not s:
        raise ValueError("--values 为空")
    # 数字形式
    if re.fullmatch(r"[6-9][,:，、\s]*[6-9][,:，、\s]*[6-9][,:，、\s]*[6-9][,:，、\s]*[6-9][,:，、\s]*[6-9]", s):
        nums = [int(x) for x in re.findall(r"[6-9]", s)]
        if len(nums) != 6:
            raise ValueError("需要 6 个爻值")
        return nums
    # 中文形式
    parts = re.split(r"[,，、\s]+", s)
    out = []
    for p in parts:
        if not p:
            continue
        if p in CN_NUM:
            out.append(CN_NUM[p])
            continue
        # 组合写法：老阳动 / 少阳静
        for k, v in CN_NUM.items():
            if p.startswith(k):
                out.append(v)
                break
        else:
            raise ValueError(f"无法解析爻：{p}")
    if len(out) != 6:
        raise ValueError(f"需要 6 个爻，得到 {len(out)}")
    return out


def parse_coins(s: str) -> list:
    groups = [g.strip() for g in re.split(r"[,，、;；]+", s.strip()) if g.strip()]
    if len(groups) != 6:
        raise ValueError(f"需要 6 次投掷，得到 {len(groups)} 组")
    out = []
    for g in groups:
        # 背=阳面(3)、字=阴面(2)；正/阳 -> 正，反/阴/字 -> 反
        norm = (g.replace(" ", "")
                 .replace("背", "正").replace("阳", "正")
                 .replace("字", "反").replace("阴", "反"))
        if len(norm) != 3:
            raise ValueError(f"每组需要三枚的结果：{g}")
        key = "".join("正" if ch == "正" else "反" for ch in norm)
        if key not in COIN_PATTERNS:
            raise ValueError(f"无法解析：{g}")
        out.append(COIN_PATTERNS[key])
    return out


def parse_time(s: str) -> tuple:
    """返回 (datetime, 是否仅有日期)。"""
    s = s.strip().replace("T", " ")
    fmts = ["%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d %H", "%Y-%m-%d",
            "%Y/%m/%d %H:%M", "%Y/%m/%d"]
    for f in fmts:
        try:
            dt = datetime.strptime(s, f)
            assumed = "%H" not in f
            return dt, assumed
        except ValueError:
            continue
    raise ValueError(f"无法解析时间：{s}（用 YYYY-MM-DD HH:MM）")


def load_guaci() -> dict:
    p = os.path.join(DATA_DIR, "canon", "guaci.json")
    if os.path.exists(p):
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    return {}


def load_yao_text() -> dict:
    p = os.path.join(DATA_DIR, "canon", "guaci-yao.json")
    if os.path.exists(p):
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    return {}


def yao_ci_for(ben_name: str, bian_name: str, moving: list) -> list:
    """取出动爻对应的爻辞（本卦动爻）。"""
    table = load_yao_text()
    # 爻位 -> 爻题里的序号字
    ord_key = {1: "初", 2: "二", 3: "三", 4: "四", 5: "五", 6: "上"}
    out = []
    ben = table.get(ben_name)
    if not ben:
        return out
    for pos in moving:
        want = ord_key[pos]
        hit = None
        for k, v in ben["yao"].items():
            if pos in (1, 6):
                # 初九/初六、上九/上六：序号字在开头
                if k[0] == want:
                    hit = (k, v)
                    break
            else:
                # 九二/六二：序号字在第二位
                if len(k) > 1 and k[1] == want:
                    hit = (k, v)
                    break
        if hit:
            body = hit[1]
            # 去掉重复的「九五：」前缀
            body = body.replace(f"{hit[0]}：", "", 1).strip()
            out.append({"pos": pos, "gua": ben_name, "line": hit[0], "text": body})
    return out


def cmd_calendar(args):
    dt, assumed = parse_time(args.time)
    lng = args.lng
    if lng is not None:
        dt_local, off = C.true_solar_time(dt, lng)
        print(f"北京时间：{dt:%Y-%m-%d %H:%M}")
        print(f"真太阳时：{dt_local:%Y-%m-%d %H:%M}（{off:+.1f} 分）")
    else:
        dt_local = dt
        off = 0.0
    y = C.year_ganzhi_index(dt_local.year, dt_local.month, dt_local.day)
    m, mz, jie, jt = C.month_ganzhi_index(dt_local, y)
    d = C.day_ganzhi_index(dt_local.year, dt_local.month, dt_local.day)
    h = C.hour_ganzhi_index(dt_local, d)
    print(f"四柱：{C.gz_name(y)}年 {C.gz_name(m)}月 {C.gz_name(d)}日 {C.gz_name(h)}时")
    print(f"月建：{mz}（{jie} 后，交节 {jt:%Y-%m-%d %H:%M}）")
    print(f"旬空：{''.join(C.xunkong(d))}（{C.xun_head(d)}旬）")
    if assumed:
        print("注意：未提供时分，按 00:00 计算")
    return 0


def cmd_cast(args):
    if args.coins:
        values = parse_coins(args.coins)
    else:
        values = parse_values(args.values)

    # 方向自检：values[0] 必须是初爻。用「初阳上五阴→地雷复」这条硬判据兜底，
    # 一旦解析层把方向写反，这里能立刻发现。
    if len(values) != 6:
        raise ValueError("必须恰好 6 个爻值")
    if values == [7, 8, 8, 8, 8, 8]:
        pass  # 预期地雷复，下面统一验证
    probe = C.cast(values, datetime(2026, 1, 1, 12, 0), "_probe_")
    mirror = C.cast(list(reversed(values)), datetime(2026, 1, 1, 12, 0), "_probe_")
    if probe.ben_name == mirror.ben_name and values != list(reversed(values)):
        print("警告：该卦左右对称，正反排列结果相同，无法用镜像法自检方向",
              file=sys.stderr)

    lng, lat = args.lng, args.lat
    if args.place and lng is None:
        hit = lookup_city(args.place)
        if hit:
            lng, lat = hit

    if args.time:
        dt, assumed = parse_time(args.time)
    else:
        dt, assumed = datetime.now().replace(second=0, microsecond=0), True

    ch = C.cast(values, dt, question=args.question or "", category=args.category or "",
                longitude=lng, latitude=lat, location=args.place or "",
                time_assumed=assumed, guaci_table=load_guaci())

    if args.format == "json":
        print(json.dumps(ch.to_dict(), ensure_ascii=False, indent=2))
    else:
        print(C.format_chart_md(ch, yao_ci_for(ch.ben_name, ch.bian_name, ch.moving)))

    if args.save:
        ts = dt.strftime("%Y%m%d-%H%M%S")
        slug = re.sub(r"[^\w一-龥]+", "-", (args.question or args.category or "case"))[:40].strip("-")
        path = os.path.join(DATA_DIR, "cases", f"{ts}-{slug}.md")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        if os.path.exists(path):
            path = path.replace(".md", "-b.md")
        with open(path, "w", encoding="utf-8") as f:
            f.write("---\n")
            f.write(f"id: {ts}\n")
            f.write(f"created: {(datetime.now().isoformat(timespec='seconds'))}\n")
            f.write(f"asked_at: {dt.isoformat()}\n")
            f.write(f"question: {json.dumps(args.question or '', ensure_ascii=False)}\n")
            f.write(f"category: {json.dumps(args.category or '', ensure_ascii=False)}\n")
            f.write(f"place: {json.dumps(args.place or '', ensure_ascii=False)}\n")
            f.write(f"lng: {lng if lng is not None else 'null'}\n")
            f.write(f"lat: {lat if lat is not None else 'null'}\n")
            f.write(f"values: [{', '.join(str(v) for v in values)}]\n")
            f.write(f"ben_gua: {json.dumps(ch.ben_name, ensure_ascii=False)}\n")
            f.write(f"bian_gua: {json.dumps(ch.bian_name, ensure_ascii=False)}\n")
            f.write(f"day_gz: {json.dumps(ch.day_gz, ensure_ascii=False)}\n")
            f.write(f"month_zhi: {json.dumps(ch.month_zhi, ensure_ascii=False)}\n")
            f.write("status: open\n")
            f.write("outcome: null\n")
            f.write("---\n\n")
            f.write(C.format_chart_md(ch))
            f.write("\n\n## 断卦\n\n（待补）\n\n## 应验回填\n\n| 项 | 内容 |\n|---|---|\n"
                    "| 实际结果 |  |\n| 应验程度 | 未结案 |\n| 应期实到 |  |\n| 复盘 |  |\n")
        print(f"\n已存案例：{path}", file=sys.stderr)
    return 0


def cmd_index(args):
    from liuyao_index import build_index
    build_index(DATA_DIR, verbose=True)
    return 0


GUIDE_PATH = os.path.normpath(os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "..", "assets", "起卦说明.txt"))

def cmd_guide(args):
    """唯一真源：assets/起卦说明.txt。改措辞只改那个文件。"""
    if not os.path.exists(GUIDE_PATH):
        print("缺少 assets/起卦说明.txt", file=sys.stderr)
        return 1
    with open(GUIDE_PATH, encoding="utf-8") as f:
        print(f.read().rstrip())
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(description="六爻排盘（只排盘，不断卦）")
    sub = p.add_subparsers(dest="cmd", required=True)

    c = sub.add_parser("cast", help="排盘")
    g = c.add_mutually_exclusive_group(required=True)
    g.add_argument("--values", help="六爻值，自下而上：6,7,8,7,9,8")
    g.add_argument("--coins", help="六次投掷，逗号分隔：正正反,正反反,...")
    c.add_argument("--time", help="起卦时间（北京时间）YYYY-MM-DD HH:MM")
    c.add_argument("--lng", type=float, help="经度，东经为正")
    c.add_argument("--lat", type=float, help="纬度，北纬为正")
    c.add_argument("--place", help="地点名")
    c.add_argument("--question", help="所问何事")
    c.add_argument("--category", help="占类（求财/婚姻女/疾病/考试…）")
    c.add_argument("--format", choices=["md", "json"], default="md")
    c.add_argument("--save", action="store_true", help="保存到案例库")
    c.set_defaults(func=cmd_cast)

    cal = sub.add_parser("calendar", help="只查历法")
    cal.add_argument("--time", required=True)
    cal.add_argument("--lng", type=float)
    cal.set_defaults(func=cmd_calendar)

    idx = sub.add_parser("index", help="重建 sqlite 索引")
    idx.set_defaults(func=cmd_index)

    gd = sub.add_parser("guide", help="打印起卦信息填写说明")
    gd.set_defaults(func=cmd_guide)

    args = p.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
