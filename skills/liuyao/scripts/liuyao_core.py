#!/usr/bin/env python3
"""
六爻排盘核心：历法、纳甲装卦、六亲、世应、六神、伏神、变卦、神煞、纳音、真太阳时。

设计原则：本模块只做确定性排盘，不做吉凶判断。断卦由人（或调用它的 agent）来做。

不使用 sxtwl 也能跑（内置节气表 + 手算日干支）；若 vendor/ 里的 sxtwl 可用，
只用于校验。
"""

from __future__ import annotations

import json
import math
import os
from dataclasses import dataclass, field, asdict
from datetime import datetime, timedelta
from typing import Optional

# ---------------------------------------------------------------------------
# 基础表
# ---------------------------------------------------------------------------

GAN = "甲乙丙丁戊己庚辛壬癸"
ZHI = "子丑寅卯辰巳午未申酉戌亥"

GAN_WX = ("木", "木", "火", "火", "土", "土", "金", "金", "水", "水")
ZHI_WX = ("水", "土", "木", "木", "土", "火", "火", "土", "金", "金", "土", "水")

WX_SHENG = {"木": "火", "火": "土", "土": "金", "金": "水", "水": "木"}
WX_KE = {"木": "土", "土": "水", "水": "火", "火": "金", "金": "木"}
WX_BY = {v: k for k, v in WX_SHENG.items()}  # 谁生我

# 三合局
SANHE = {
    "申子辰": "水",
    "亥卯未": "木",
    "寅午戌": "火",
    "巳酉丑": "金",
}
# 三会局
SANHUI = {"寅卯辰": "木", "巳午未": "火", "申酉戌": "金", "亥子丑": "水"}

# 地支六合
LIUHE_ZHI = {
    "子": "丑", "丑": "子", "寅": "亥", "亥": "寅",
    "卯": "戌", "戌": "卯", "辰": "酉", "酉": "辰",
    "巳": "申", "申": "巳", "午": "未", "未": "午",
}
# 地支六冲
LIUCHONG_ZHI = {
    "子": "午", "午": "子", "丑": "未", "未": "丑",
    "寅": "申", "申": "寅", "卯": "酉", "酉": "卯",
    "辰": "戌", "戌": "辰", "巳": "亥", "亥": "巳",
}
# 地支三刑
XING = {
    "寅": ("巳",), "巳": ("申",), "申": ("寅",),  # 无恩之刑（寅巳申）
    "丑": ("戌",), "戌": ("未",), "未": ("丑",),  # 恃势之刑（丑戌未）
    "子": ("卯",), "卯": ("子",),                  # 无礼之刑
    "辰": (), "午": (), "酉": (), "亥": (),        # 自刑：辰午酉亥各见为自刑
}
SELF_XING = ("辰", "午", "酉", "亥")

# 地支六害
LIUHAI_ZHI = {
    "子": "未", "未": "子", "丑": "午", "午": "丑",
    "寅": "巳", "巳": "寅", "卯": "辰", "辰": "卯",
    "申": "亥", "亥": "申", "酉": "戌", "戌": "酉",
}

# 化进神 / 化退神（成对，前者为进）
JIN_TUI = (
    ("亥", "子"), ("寅", "卯"), ("巳", "午"), ("申", "酉"),
    ("丑", "辰"), ("辰", "未"), ("未", "戌"), ("戌", "丑"),
)
JIN_SET = set(JIN_TUI)
TUI_SET = {(b, a) for a, b in JIN_TUI}

# 十二长生（五行 -> 长生地支起，阳顺阴逆；六爻常用阳生阴死）
CHANGSHENG = {
    "木": "亥", "火": "寅", "金": "巳", "水": "申", "土": "寅",
}
# 长生十二宫序列（阳顺）
CS_SEQ = ("长生", "沐浴", "冠带", "临官", "帝旺", "衰", "病", "死", "墓", "绝", "胎", "养")
# 墓
MU = {"木": "未", "火": "戌", "土": "戌", "金": "丑", "水": "辰"}
# 绝
JUE = {"木": "申", "火": "亥", "土": "亥", "金": "寅", "水": "巳"}

# 八宫：binary(自下而上) -> 卦名
YAO_TRIGRAM = {
    "111": "乾", "110": "兑", "101": "离", "100": "震",
    "011": "巽", "010": "坎", "001": "艮", "000": "坤",
}
TRIGRAM_BIN = {v: k for k, v in YAO_TRIGRAM.items()}
TRIGRAM_WX = {"乾": "金", "兑": "金", "离": "火", "震": "木",
               "巽": "木", "坎": "水", "艮": "土", "坤": "土"}
TRIGRAM_SYM = {"乾": "☰", "兑": "☱", "离": "☲", "震": "☳",
               "巽": "☴", "坎": "☵", "艮": "☶", "坤": "☷"}
TRIGRAM_NATURE = {"乾": "天", "兑": "泽", "离": "火", "震": "雷",
                  "巽": "风", "坎": "水", "艮": "山", "坤": "地"}
TRIGRAM_DIR = {"乾": "西北", "兑": "西", "离": "南", "震": "东",
               "巽": "东南", "坎": "北", "艮": "东北", "坤": "西南"}

# 纳甲：内卦三爻 / 外卦三爻的 (天干, 三个地支自下而上)
NAJIA = {
    "乾": ("甲", ("子", "寅", "辰"), "壬", ("午", "申", "戌")),
    "兑": ("丁", ("巳", "卯", "丑"), "丁", ("亥", "酉", "未")),
    "离": ("己", ("卯", "丑", "亥"), "己", ("酉", "未", "巳")),
    "震": ("庚", ("子", "寅", "辰"), "庚", ("午", "申", "戌")),
    "巽": ("辛", ("丑", "亥", "酉"), "辛", ("未", "巳", "卯")),
    "坎": ("戊", ("寅", "辰", "午"), "戊", ("申", "戌", "子")),
    "艮": ("丙", ("辰", "午", "申"), "丙", ("戌", "子", "寅")),
    "坤": ("乙", ("未", "巳", "卯"), "癸", ("丑", "亥", "酉")),
}

QIN6 = ("兄弟", "父母", "官鬼", "妻财", "子孙")
QIN6_ORDER = {v: i for i, v in enumerate(QIN6)}

LIUSHEN = ("青龙", "朱雀", "勾陈", "螣蛇", "白虎", "玄武")
# 日干起六神
LIUSHEN_START = {"甲": 0, "乙": 0, "丙": 1, "丁": 1, "戊": 2,
                 "己": 2, "庚": 4, "辛": 4, "壬": 5, "癸": 5}
LIUSHEN_WX = {"青龙": "木", "朱雀": "火", "勾陈": "土",
              "螣蛇": "土", "白虎": "金", "玄武": "水"}

# 60 甲子纳音
NAYIN_60 = (
    "海中金", "炉中火", "大林木", "路旁土", "剑锋金", "山头火",
    "涧下水", "城头土", "白蜡金", "杨柳木", "泉中水", "屋上土",
    "霹雳火", "松柏木", "长流水", "砂中金", "山下火", "平地木",
    "壁上土", "金箔金", "覆灯火", "天河水", "大驿土", "钗钏金",
    "桑柘木", "大溪水", "沙中土", "天上火", "石榴木", "大海水",
)

# 六冲卦 / 六合卦（卦码，自下而上）
LIUCHONG_BIN = {"111100", "100111"}          # 雷天大壮、天雷无妄
LIUHE_BIN = {"000111", "010110", "001101", "000100",   # 天地否、泽水困、火山旅、雷地豫
             "110010", "101001", "100000", "111000"}   # 水泽节、山火贲、地雷复、地天泰

# 神煞（按日支或日干取）
YIMA = {"申": "寅", "子": "寅", "辰": "寅", "寅": "申", "午": "申", "戌": "申",
         "巳": "亥", "酉": "亥", "丑": "亥", "亥": "巳", "卯": "巳", "未": "巳"}
TAOHUA = {"申": "酉", "子": "酉", "辰": "酉", "寅": "卯", "午": "卯", "戌": "卯",
           "巳": "午", "酉": "午", "丑": "午", "亥": "子", "卯": "子", "未": "子"}
JIANGXING = {"申": "子", "子": "子", "辰": "子", "寅": "午", "午": "午", "戌": "午",
              "巳": "酉", "酉": "酉", "丑": "酉", "亥": "卯", "卯": "卯", "未": "卯"}
HUAGAI = {"申": "辰", "子": "辰", "辰": "辰", "寅": "戌", "午": "戌", "戌": "戌",
           "巳": "丑", "酉": "丑", "丑": "丑", "亥": "未", "卯": "未", "未": "未"}
JIECHA = {"申": "巳", "子": "巳", "辰": "巳", "寅": "亥", "午": "亥", "戌": "亥",
           "巳": "寅", "酉": "寅", "丑": "寅", "亥": "申", "卯": "申", "未": "申"}
ZAISHA = {"申": "午", "子": "午", "辰": "午", "寅": "子", "午": "子", "戌": "子",
           "巳": "卯", "酉": "卯", "丑": "卯", "亥": "酉", "卯": "酉", "未": "酉"}
WANGSHEN = {"申": "亥", "子": "亥", "辰": "亥", "寅": "巳", "午": "巳", "戌": "巳",
             "巳": "申", "酉": "申", "丑": "申", "亥": "寅", "卯": "寅", "未": "寅"}
# 天乙贵人（日干）
TIANYI = {"甲": ("丑", "未"), "戊": ("丑", "未"), "乙": ("子", "申"), "己": ("子", "申"),
           "丙": ("亥", "酉"), "丁": ("亥", "酉"), "壬": ("卯", "巳"), "癸": ("卯", "巳"),
           "庚": ("午", "寅"), "辛": ("午", "寅")}
# 羊刃（日干）
YANGREN = {"甲": "卯", "乙": "寅", "丙": "午", "丁": "巳", "戊": "午",
            "己": "巳", "庚": "酉", "辛": "申", "壬": "子", "癸": "亥"}
# 月德（月支 -> 天干，判日干是否得月德；六爻中仅作参考）
YUEDE = {"寅": "丙", "午": "丙", "戌": "丙", "申": "壬", "子": "壬", "辰": "壬",
          "亥": "甲", "卯": "甲", "未": "甲", "巳": "庚", "酉": "庚", "丑": "庚"}
# 天喜（月支，按季节：春戌夏丑秋辰冬未）
TIANXI = {"寅": "戌", "卯": "戌", "辰": "戌", "巳": "丑", "午": "丑", "未": "丑",
           "申": "辰", "酉": "辰", "戌": "辰", "亥": "未", "子": "未", "丑": "未"}

GUA64 = {
    "111111": "乾为天", "011111": "天风姤", "001111": "天山遁", "000111": "天地否",
    "000011": "风地观", "000001": "山地剥", "000101": "火地晋", "111101": "火天大有",
    "110110": "兑为泽", "010110": "泽水困", "000110": "泽地萃", "001110": "泽山咸",
    "001010": "水山蹇", "001000": "地山谦", "001100": "雷山小过", "110100": "雷泽归妹",
    "101101": "离为火", "001101": "火山旅", "011101": "火风鼎", "010101": "火水未济",
    "010001": "山水蒙", "010011": "风水涣", "010111": "天水讼", "101111": "天火同人",
    "100100": "震为雷", "000100": "雷地豫", "010100": "雷水解", "011100": "雷风恒",
    "011000": "地风升", "011010": "水风井", "011110": "泽风大过", "100110": "泽雷随",
    "011011": "巽为风", "111011": "风天小畜", "101011": "风火家人", "100011": "风雷益",
    "100111": "天雷无妄", "100101": "火雷噬嗑", "100001": "山雷颐", "011001": "山风蛊",
    "010010": "坎为水", "110010": "水泽节", "100010": "水雷屯", "101010": "水火既济",
    "101110": "泽火革", "101100": "雷火丰", "101000": "地火明夷", "010000": "地水师",
    "001001": "艮为山", "101001": "山火贲", "111001": "山天大畜", "110001": "山泽损",
    "110101": "火泽睽", "110111": "天泽履", "110011": "风泽中孚", "001011": "风山渐",
    "000000": "坤为地", "100000": "地雷复", "110000": "地泽临", "111000": "地天泰",
    "111100": "雷天大壮", "111110": "泽天夬", "111010": "水天需", "000010": "水地比",
}

# 占事 -> 用神 参考
YONGSHEN_TABLE = {
    "求财": "妻财", "财运": "妻财", "买卖": "妻财", "价格": "妻财",
    "求官": "官鬼", "升职": "官鬼", "考试": "官鬼", "功名": "官鬼", "诉讼": "官鬼",
    "事业": "官鬼", "工作": "官鬼", "疾病": "官鬼", "病": "官鬼", "灾祸": "官鬼",
    "婚姻男": "妻财", "婚姻女": "官鬼", "恋爱男": "妻财", "恋爱女": "官鬼",
    "父母": "父母", "长辈": "父母", "房屋": "父母", "宅": "父母", "学业": "父母",
    "文书": "父母", "合同": "父母", "消息": "父母", "车辆": "父母",
    "子女": "子孙", "小辈": "子孙", "医药": "子孙", "僧道": "子孙",
    "兄弟": "兄弟", "朋友": "兄弟", "同辈": "兄弟", "竞争": "兄弟",
}

# ---------------------------------------------------------------------------
# 历法
# ---------------------------------------------------------------------------

_JDN_GZ_OFFSET = 49  # (甲子日 index - JDN) mod 60，已用 sxtwl 在 1900-2100 多点校验

# 24 节气名，索引与 sxtwl jqIndex 一致（0=冬至）
JIEQI_NAMES = ("冬至", "小寒", "大寒", "立春", "雨水", "惊蛰", "春分", "清明",
               "谷雨", "立夏", "小满", "芒种", "夏至", "小暑", "大暑", "立秋",
               "处暑", "白露", "秋分", "寒露", "霜降", "立冬", "小雪", "大雪")
# 「节」的索引 -> (月支, 该月起始节气名)
JIE_TO_MONTH = {
    3: ("寅", "立春"), 5: ("卯", "惊蛰"), 7: ("辰", "清明"), 9: ("巳", "立夏"),
    11: ("午", "芒种"), 13: ("未", "小暑"), 15: ("申", "立秋"), 17: ("酉", "白露"),
    19: ("戌", "寒露"), 21: ("亥", "立冬"), 23: ("子", "大雪"), 1: ("丑", "小寒"),
}

_HERE = os.path.dirname(os.path.abspath(__file__))
_TERMS_CACHE: Optional[list] = None


def _load_terms() -> list:
    """加载冻结的 1900-2100 节气表；缺失则现场生成。"""
    global _TERMS_CACHE
    if _TERMS_CACHE is not None:
        return _TERMS_CACHE
    path = os.path.join(_HERE, "solar_terms_1900_2100.json")
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            _TERMS_CACHE = json.load(f)
        return _TERMS_CACHE
    _TERMS_CACHE = _generate_terms()
    return _TERMS_CACHE


def _generate_terms() -> list:
    """用 vendor 里的 sxtwl 生成节气表（一次性）。"""
    import sys
    vend = os.path.join(os.path.dirname(_HERE), "vendor")
    if vend not in sys.path:
        sys.path.insert(0, vend)
    import sxtwl  # type: ignore

    table = []
    for y in range(1900, 2101):
        for it in sxtwl.getJieQiByYear(y):
            t = sxtwl.JD2DD(it.jd)
            table.append([int(it.jqIndex), int(t.Y), int(t.M), int(t.D),
                          round(t.h * 60 + t.m + t.s / 60, 2)])
    table.sort(key=lambda r: (r[1], r[2], r[3], r[4]))
    return table


def solar_term_time(year: int, jq_index: int) -> Optional[datetime]:
    """某年某节气的北京时间（不校正经度）。"""
    terms = _load_terms()
    for idx, y, m, d, mins in terms:
        if y == year and idx == jq_index:
            return datetime(y, m, d, 0, 0) + timedelta(minutes=mins)
    return None


def last_term_before(dt: datetime) -> tuple:
    """返回 dt 之前最近的节气 (jqIndex, 节气时间)。"""
    terms = _load_terms()
    best = None
    for idx, y, m, d, mins in terms:
        t = datetime(y, m, d, 0, 0) + timedelta(minutes=mins)
        if t <= dt:
            best = (idx, t)
        elif t > dt and best is not None:
            pass
    if best is None:
        return (-1, None)
    return best


def ganzhi_index(tg: int, dz: int) -> int:
    for i in range(60):
        if i % 10 == tg and i % 12 == dz:
            return i
    raise ValueError("invalid ganzhi")


def gz_name(idx: int) -> str:
    idx %= 60
    return GAN[idx % 10] + ZHI[idx % 12]


def jdn(y: int, m: int, d: int) -> int:
    a = (14 - m) // 12
    y2 = y + 4800 - a
    m2 = m + 12 * a - 3
    return d + (153 * m2 + 2) // 5 + 365 * y2 + y2 // 4 - y2 // 100 + y2 // 400 - 32045


def day_ganzhi_index(y: int, m: int, d: int) -> int:
    return (jdn(y, m, d) + _JDN_GZ_OFFSET) % 60


def year_ganzhi_index(year: int, month: int, day: int,
                      use_lichun: bool = True) -> int:
    """年干支。六爻以立春换年（默认 True）。"""
    y = year
    if use_lichun:
        lc = solar_term_time(year, 3)  # 立春
        if lc is not None and datetime(year, month, day) < datetime(lc.year, lc.month, lc.day):
            y -= 1
    return (y - 4) % 60  # 公元 4 年为甲子


def month_ganzhi_index(dt: datetime, year_gz: int) -> tuple:
    """月干支。返回 (干支index, 月支, 起始节气名, 节气时间)。

    月建以「节」为界（立春起寅月），月干用五虎遁。
    """
    idx, term_dt = last_term_before(dt)
    if idx not in JIE_TO_MONTH:
        # 落在两节之间不应发生；向回找最近的「节」
        terms = _load_terms()
        cand = [r for r in terms
                if r[0] in JIE_TO_MONTH
                and datetime(r[1], r[2], r[3], 0, 0) + timedelta(minutes=r[4]) <= dt]
        if not cand:
            raise ValueError("no jie found before %s" % dt)
        r = cand[-1]
        idx = r[0]
        term_dt = datetime(r[1], r[2], r[3], 0, 0) + timedelta(minutes=r[4])
    zhi, jie_name = JIE_TO_MONTH[idx]
    # 五虎遁：甲己之年丙作首 -> 寅月天干
    year_tg = year_gz % 10
    start_gan = {0: 2, 5: 2, 1: 4, 6: 4, 2: 6, 7: 6, 3: 8, 8: 8, 4: 0, 9: 0}[year_tg]
    # 寅月为 start_gan+寅；月支顺序 寅卯辰巳午未申酉戌亥子丑
    month_order = "寅卯辰巳午未申酉戌亥子丑"
    offset = month_order.index(zhi)
    tg = (start_gan + offset) % 10
    dz_index = ZHI.index(zhi)
    return ganzhi_index(tg, dz_index), zhi, jie_name, term_dt


def hour_ganzhi_index(dt: datetime, day_gz: int) -> int:
    """时干支（五鼠遁）。子时 23:00-00:59。"""
    zhi_hour = ((dt.hour + 1) // 2) % 12  # 23,0 -> 子(0)
    day_tg = day_gz % 10
    start_gan = {0: 0, 5: 0, 1: 2, 6: 2, 2: 4, 7: 4, 3: 6, 8: 6, 4: 8, 9: 8}[day_tg]
    tg = (start_gan + zhi_hour) % 10
    return ganzhi_index(tg, zhi_hour)


def xunkong(day_gz_index: int) -> tuple:
    """旬空（空亡）两个地支。"""
    xun = day_gz_index // 10  # 0..5 -> 甲子旬...
    # 甲子旬空戌亥、甲戌旬空申酉、甲申旬空午未、甲午旬空辰巳、甲辰旬空寅卯、甲寅旬空子丑
    kong = ("戌亥", "申酉", "午未", "辰巳", "寅卯", "子丑")[xun]
    return (kong[0], kong[1])


def xun_head(day_gz_index: int) -> str:
    """本旬首（甲X）。"""
    return gz_name(day_gz_index - day_gz_index % 10)


def equation_of_time_minutes(dt: datetime) -> float:
    """均时差（分钟），近似公式，误差约 ±30 秒。"""
    n = dt.timetuple().tm_yday
    b = 2 * math.pi * (n - 81) / 364
    return 9.87 * math.sin(2 * b) - 7.53 * math.cos(b) - 1.5 * math.sin(b)


def true_solar_time(dt: datetime, longitude: float,
                    use_eot: bool = True) -> tuple:
    """由北京时间 + 经度得到真太阳时。

    返回 (真太阳时 datetime, 分钟偏移)。
    东经为正。中国以东经 120° 为北京时间基准。
    """
    minutes = (longitude - 120.0) * 4.0
    if use_eot:
        minutes += equation_of_time_minutes(dt)
    return dt + timedelta(minutes=minutes), minutes


# ---------------------------------------------------------------------------
# 装卦
# ---------------------------------------------------------------------------

def hexagram_binary(lines_bottom_up: list) -> str:
    """6/7/8/9 序列（自下而上）-> 本卦二进制（自下而上）。"""
    return "".join("1" if v in (7, 9) else "0" for v in lines_bottom_up)


def changed_binary(lines_bottom_up: list) -> str:
    return "".join("1" if (v in (7, 9)) ^ (v in (6, 9)) else "0"
                   for v in lines_bottom_up)


def trigram_of(binary3: str) -> str:
    return YAO_TRIGRAM[binary3]


# 八宫生成规则：每宫八卦由该宫纯卦翻爻而来（位次 1-based，自下而上）。
# 标准次序：八纯(世6) → 一世(1) → 二世(2) → 三世(3) → 四世(4) → 五世(5)
#          → 游魂(世4) → 归魂(世3)
_PALACE_SEQ = (
    ("本宫", 6, ()),
    ("一世", 1, (1,)),
    ("二世", 2, (1, 2)),
    ("三世", 3, (1, 2, 3)),
    ("四世", 4, (1, 2, 3, 4)),
    ("五世", 5, (1, 2, 3, 4, 5)),
    ("游魂", 4, (1, 2, 3, 5)),
    ("归魂", 3, (5,)),
)


def _build_palace_table() -> dict:
    """生成 binary -> (宫, 世, 应, 游魂/归魂标签)。"""
    table = {}
    for gong, tri in TRIGRAM_BIN.items():
        pure = tri * 2  # 自下而上，下卦 + 上卦
        for label, shi, flips in _PALACE_SEQ:
            bits = list(pure)
            for p in flips:
                bits[p - 1] = "1" if bits[p - 1] == "0" else "0"
            b = "".join(bits)
            ying = shi - 3 if shi > 3 else shi + 3
            hun = label if label in ("游魂", "归魂") else ""
            table[b] = (gong, shi, ying, hun)
    return table


_PALACE_TABLE = _build_palace_table()


def gua_gong_and_shi(binary: str) -> tuple:
    """卦宫 + 世爻 + 应爻 + 游魂/归魂，查八宫表。"""
    if binary not in _PALACE_TABLE:
        raise ValueError("非法卦码 %s" % binary)
    return _PALACE_TABLE[binary]


def najia_lines(binary: str) -> list:
    """逐爻纳甲 [(天干, 地支), ...] 自下而上。"""
    nei, wai = binary[:3], binary[3:]
    g_nei = trigram_of(nei)
    g_wai = trigram_of(wai)
    g1, zhi_nei, g2, zhi_wai = NAJIA[g_nei][0], NAJIA[g_nei][1], None, None
    ng = NAJIA[g_nei]
    wg = NAJIA[g_wai]
    res = [(ng[0], z) for z in ng[1]] + [(wg[2], z) for z in wg[3]]
    return res


def liuqin(gong_wx: str, yao_wx: str) -> str:
    """六亲：以卦宫五行为「我」。

    同我=兄弟；生我=父母；克我=官鬼；我克=妻财；我生=子孙。
    """
    if yao_wx == gong_wx:
        return "兄弟"
    if WX_BY.get(gong_wx) == yao_wx:
        return "父母"
    if WX_KE.get(yao_wx) == gong_wx:
        return "官鬼"
    if WX_KE.get(gong_wx) == yao_wx:
        return "妻财"
    if WX_SHENG.get(gong_wx) == yao_wx:
        return "子孙"
    raise ValueError(f"五行关系异常 {gong_wx}/{yao_wx}")


def liang12(wx: str, zhi: str) -> str:
    """十二长生（阳顺）：五行在支上的状态。"""
    start = CHANGSHENG[wx]
    i = (ZHI.index(zhi) - ZHI.index(start)) % 12
    return CS_SEQ[i]


def nayin_of(gz_idx: int) -> str:
    return NAYIN_60[(gz_idx % 60) // 2]


def liushen_of(day_gan: str) -> list:
    """六神自初爻向上排列。"""
    s = LIUSHEN_START[day_gan]
    return [LIUSHEN[(s + i) % 6] for i in range(6)]


def kong_flags(zhi: str, kong: tuple) -> bool:
    return zhi in kong


def shensha_for(zhi: str, day_zhi: str, day_gan: str, month_zhi: str) -> list:
    """某爻地支命中的神煞名。"""
    out = []
    for name, table, key in (
        ("驿马", YIMA, day_zhi), ("桃花", TAOHUA, day_zhi),
        ("将星", JIANGXING, day_zhi), ("华盖", HUAGAI, day_zhi),
        ("劫煞", JIECHA, day_zhi), ("灾煞", ZAISHA, day_zhi),
        ("亡神", WANGSHEN, day_zhi),
    ):
        if table.get(key) == zhi:
            out.append(name)
    if zhi in TIANYI.get(day_gan, ()):
        out.append("天乙贵人")
    if YANGREN.get(day_gan) == zhi:
        out.append("羊刃")
    if TIANXI.get(month_zhi) == zhi:
        out.append("天喜")
    return out


def _tri(binary: str, i: int) -> str:
    """取一爻所在的三爻组（下卦或上卦）。"""
    return binary[:3] if i < 3 else binary[3:]


def _apply_flip(binary: str, pos: int) -> str:
    p = pos - 1
    return binary[:p] + ("1" if binary[p] == "0" else "0") + binary[p + 1:]


def hu_gua(binary: str) -> str:
    """互卦：取二三四爻为下卦、三四五爻为上卦（自下而上）。"""
    return binary[1:4] + binary[2:5]


# ---------------------------------------------------------------------------
# 主排盘
# ---------------------------------------------------------------------------

@dataclass
class Chart:
    input_values: list
    asked_at: str
    question: str = ""
    category: str = ""
    longitude: Optional[float] = None
    latitude: Optional[float] = None
    location: str = ""
    birth_year: Optional[int] = None
    gender: str = ""
    note: str = ""
    # 时间
    true_solar: str = ""
    tst_offset_min: float = 0.0
    time_assumed: bool = False
    # 历法
    year_gz: str = ""
    month_gz: str = ""
    day_gz: str = ""
    hour_gz: str = ""
    month_zhi: str = ""
    month_jie: str = ""
    month_jie_time: str = ""
    xunkong: tuple = ()
    xun_head: str = ""
    tai_sui: str = ""
    # 卦
    ben_binary: str = ""
    ben_name: str = ""
    ben_gong: str = ""
    ben_gong_wx: str = ""
    shi: int = 0
    ying: int = 0
    hun: str = ""
    gua_type: list = field(default_factory=list)
    bian_binary: str = ""
    bian_name: str = ""
    bian_gong: str = ""
    bian_gong_wx: str = ""
    moving: list = field(default_factory=list)
    lines: list = field(default_factory=list)
    bian_lines: list = field(default_factory=list)
    fushen: list = field(default_factory=list)
    relations: list = field(default_factory=list)
    sanhe: list = field(default_factory=list)
    liuhe: list = field(default_factory=list)
    hu_gua_name: str = ""
    hu_gua_binary: str = ""
    yongshen_hint: str = ""
    guaci: str = ""
    bian_guaci: str = ""
    warnings: list = field(default_factory=list)

    def to_dict(self) -> dict:
        d = asdict(self)
        d["xunkong"] = list(self.xunkong)
        return d


def _gua_type(binary: str) -> list:
    out = []
    pure = binary[:3] == binary[3:]
    if pure:
        out.append("八纯")
        # 八纯卦纳甲六爻全冲，故八纯必为六冲卦
        out.append("六冲")
    elif binary in LIUCHONG_BIN:
        out.append("六冲")
    if binary in LIUHE_BIN:
        out.append("六合")
    return out


def cast(values: list, asked_at: datetime, question: str = "", category: str = "",
         longitude: Optional[float] = None, latitude: Optional[float] = None,
         location: str = "", time_assumed: bool = False,
         guaci_table: Optional[dict] = None) -> Chart:
    """核心排盘。

    values: 六爻值，自下而上，6/7/8/9。
    asked_at: 起卦的北京时间（naive datetime）。
    longitude: 东经为正；None 则不做真太阳时校正。
    """
    if len(values) != 6 or any(v not in (6, 7, 8, 9) for v in values):
        raise ValueError("values 必须是 6 个 6/7/8/9，自下而上")

    ch = Chart(input_values=list(values), asked_at=asked_at.isoformat(),
               question=question, category=category,
               longitude=longitude, latitude=latitude, location=location,
               time_assumed=time_assumed)

    local_dt = asked_at
    if longitude is not None:
        tst, off = true_solar_time(asked_at, longitude)
        ch.true_solar = tst.strftime("%Y-%m-%d %H:%M")
        ch.tst_offset_min = round(off, 2)
        local_dt = tst
    else:
        ch.true_solar = asked_at.strftime("%Y-%m-%d %H:%M")
        ch.warnings.append("未提供经纬度，按北京时间排盘，未做真太阳时校正")

    # 历法
    y_gz = year_ganzhi_index(local_dt.year, local_dt.month, local_dt.day)
    m_gz, m_zhi, jie_name, jie_dt = month_ganzhi_index(local_dt, y_gz)
    d_gz = day_ganzhi_index(local_dt.year, local_dt.month, local_dt.day)
    h_gz = hour_ganzhi_index(local_dt, d_gz)

    ch.year_gz = gz_name(y_gz)
    ch.month_gz = gz_name(m_gz)
    ch.day_gz = gz_name(d_gz)
    ch.hour_gz = gz_name(h_gz)
    ch.month_zhi = m_zhi
    ch.month_jie = jie_name
    ch.month_jie_time = jie_dt.strftime("%Y-%m-%d %H:%M") if jie_dt else ""
    ch.xunkong = xunkong(d_gz)
    ch.xun_head = xun_head(d_gz)
    ch.tai_sui = gz_name(y_gz)[1]

    day_gan = GAN[d_gz % 10]
    day_zhi = ZHI[d_gz % 12]

    # 卦
    ben = hexagram_binary(values)
    ch.ben_binary = ben
    ch.ben_name = GUA64.get(ben, "")
    gong, shi, ying, hun = gua_gong_and_shi(ben)
    ch.ben_gong = gong
    ch.ben_gong_wx = TRIGRAM_WX[gong]
    ch.shi, ch.ying, ch.hun = shi, ying, hun
    ch.gua_type = _gua_type(ben)
    ch.moving = [i + 1 for i, v in enumerate(values) if v in (6, 9)]

    bian = changed_binary(values)
    ch.bian_binary = bian
    if bian != ben:
        ch.bian_name = GUA64.get(bian, "")
        bgong, bshi, bying, bhun = gua_gong_and_shi(bian)
        ch.bian_gong = bgong
        ch.bian_gong_wx = TRIGRAM_WX[bgong]
    else:
        ch.bian_name = ""

    # 六神
    shen = liushen_of(day_gan)

    # 逐爻
    nj = najia_lines(ben)
    zhi_count = {}
    for _g, _z in nj:
        zhi_count[_z] = zhi_count.get(_z, 0) + 1
    lines = []
    for i in range(6):
        v = values[i]
        g, z = nj[i]
        gz_idx = ganzhi_index(GAN.index(g), ZHI.index(z))
        yao_wx = ZHI_WX[ZHI.index(z)]
        # 六亲：以本卦宫五行为我
        qin = liuqin(ch.ben_gong_wx, yao_wx)
        yin_yang = "阳" if v in (7, 9) else "阴"
        dong = v in (6, 9)
        line = {
            "pos": i + 1,
            "pos_name": ("初爻", "二爻", "三爻", "四爻", "五爻", "上爻")[i],
            "value": v,
            "old_young": "老阳" if v == 9 else "老阴" if v == 6 else "少阳" if v == 7 else "少阴",
            "yin_yang": yin_yang,
            "moving": dong,
            "gan": g,
            "zhi": z,
            "ganzhi": g + z,
            "wx": yao_wx,
            "qin": qin,
            "shen": shen[i],
            "nayin": nayin_of(gz_idx),
            "chang_sheng": liang12(yao_wx, z),
            "kong": kong_flags(z, ch.xunkong),
            "shi": shi == i + 1,
            "ying": ying == i + 1,
            "shensha": shensha_for(z, day_zhi, day_gan, m_zhi),
            "marks": [],
        }
        # 月破：爻支被月建冲
        if LIUCHONG_ZHI.get(z) == m_zhi:
            line["marks"].append("月破")
        # 日破：爻支被日辰冲
        if LIUCHONG_ZHI.get(z) == day_zhi:
            line["marks"].append("日破")
        # 日合 / 月合
        if LIUHE_ZHI.get(z) == day_zhi:
            line["marks"].append("日合")
        if LIUHE_ZHI.get(z) == m_zhi:
            line["marks"].append("月合")
        # 自刑：需同支再现（另一爻 / 日辰 / 月建同支）
        if z in SELF_XING and (z == day_zhi or z == m_zhi or zhi_count[z] > 1):
            line["marks"].append("自刑")
        lines.append(line)
    ch.lines = lines

    # 变卦六亲（双口径）
    if ch.bian_name:
        bnj = najia_lines(bian)
        blines = []
        for i in range(6):
            g2, z2 = bnj[i]
            yao_wx2 = ZHI_WX[ZHI.index(z2)]
            gz_idx2 = ganzhi_index(GAN.index(g2), ZHI.index(z2))
            blines.append({
                "pos": i + 1,
                "gan": g2, "zhi": z2, "ganzhi": g2 + z2,
                "wx": yao_wx2,
                "qin_bian_gong": liuqin(ch.bian_gong_wx, yao_wx2),   # 主流：变卦宫为「我」
                "qin_ben_gong": liuqin(ch.ben_gong_wx, yao_wx2),      # 备选：本卦宫为「我」
                "nayin": nayin_of(gz_idx2),
                "chang_sheng": liang12(yao_wx2, z2),
                "changed_here": i + 1 in ch.moving,
            })
        ch.bian_lines = blines

    # 伏神：本宫首卦（八纯）在本卦中缺的六亲
    base_gong = gong
    base_bin = TRIGRAM_BIN[base_gong] * 2
    base_nj = najia_lines(base_bin)
    present = {line["qin"] for line in lines}
    fushen = []
    for i in range(6):
        g3, z3 = base_nj[i]
        yao_wx3 = ZHI_WX[ZHI.index(z3)]
        q3 = liuqin(ch.ben_gong_wx, yao_wx3)
        if q3 not in present:
            # 飞神：本卦同位爻
            fei = lines[i]
            fushen.append({
                "qin": q3,
                "pos": i + 1,
                "ganzhi": g3 + z3,
                "wx": yao_wx3,
                "nayin": nayin_of(ganzhi_index(GAN.index(g3), ZHI.index(z3))),
                "fei": fei["ganzhi"],
                "fei_qin": fei["qin"],
                "note": "伏于本宫首卦同位；飞神为" + fei["ganzhi"] + fei["qin"],
            })
    ch.fushen = fushen

    # 互卦
    hu = hu_gua(ben)
    ch.hu_gua_binary = hu
    ch.hu_gua_name = GUA64.get(hu, "")

    # ---- 结构性关系（只列事实，不判断吉凶） ----
    mov = set(ch.moving)
    rels = []

    # 爻与爻：六冲 / 六合（只列世应、动爻参与的，避免噪音）
    key_pos = set(mov) | {shi, ying}
    for i in range(6):
        for j in range(i + 1, 6):
            if (i + 1) not in key_pos and (j + 1) not in key_pos:
                continue
            a, b = lines[i]["zhi"], lines[j]["zhi"]
            if LIUCHONG_ZHI.get(a) == b:
                rels.append({"type": "六冲", "lines": [i + 1, j + 1],
                             "detail": f"{a}冲{b}"})
            elif LIUHE_ZHI.get(a) == b:
                rels.append({"type": "六合", "lines": [i + 1, j + 1],
                             "detail": f"{a}合{b}"})
            elif LIUHAI_ZHI.get(a) == b:
                rels.append({"type": "六害", "lines": [i + 1, j + 1],
                             "detail": f"{a}害{b}"})

    # 动爻：回头生克、化进神退神、化空、伏吟
    for pos in ch.moving:
        i = pos - 1
        old_z = lines[i]["zhi"]
        new_z = ch.bian_lines[i]["zhi"] if ch.bian_lines else old_z
        old_wx = ZHI_WX[ZHI.index(old_z)]
        new_wx = ZHI_WX[ZHI.index(new_z)]
        if new_z == old_z:
            rels.append({"type": "伏吟", "lines": [pos],
                         "detail": f"{pos}爻 {old_z} 变 {new_z}，地支不变"})
        else:
            if WX_SHENG[new_wx] == old_wx:
                rels.append({"type": "回头生", "lines": [pos],
                             "detail": f"{old_z}→{new_z}，{new_wx}生{old_wx}"})
            if WX_KE[new_wx] == old_wx:
                rels.append({"type": "回头克", "lines": [pos],
                             "detail": f"{old_z}→{new_z}，{new_wx}克{old_wx}"})
            if (old_z, new_z) in JIN_SET:
                rels.append({"type": "化进神", "lines": [pos],
                             "detail": f"{old_z}→{new_z}"})
            if (old_z, new_z) in TUI_SET:
                rels.append({"type": "化退神", "lines": [pos],
                             "detail": f"{old_z}→{new_z}"})
        if new_z in ch.xunkong:
            rels.append({"type": "化空", "lines": [pos],
                         "detail": f"{pos}爻 化{new_z}，落旬空"})

    # 暗动：静爻被日冲，且得月建生扶/临月/月合
    for i in range(6):
        if (i + 1) in mov:
            continue
        z = lines[i]["zhi"]
        if LIUCHONG_ZHI.get(z) == day_zhi:
            wx = ZHI_WX[ZHI.index(z)]
            month_wx = ZHI_WX[ZHI.index(m_zhi)]
            strong = (z == m_zhi or LIUHE_ZHI.get(z) == m_zhi
                      or WX_SHENG[month_wx] == wx)
            if strong:
                rels.append({"type": "暗动", "lines": [i + 1],
                             "detail": f"{i+1}爻 {z} 静而受日辰冲，得月建扶"})

    # 月建 / 日辰对每爻的生克（用神判断的原料）
    for i in range(6):
        z = lines[i]["zhi"]
        wx = ZHI_WX[ZHI.index(z)]
        month_wx = ZHI_WX[ZHI.index(m_zhi)]
        day_wx = ZHI_WX[ZHI.index(day_zhi)]
        tags = []
        if z == m_zhi:
            tags.append("临月建")
        if z == day_zhi:
            tags.append("临日辰")
        if WX_SHENG[month_wx] == wx:
            tags.append("月建生")
        if WX_KE[month_wx] == wx:
            tags.append("月建克")
        if WX_SHENG[day_wx] == wx:
            tags.append("日辰生")
        if WX_KE[day_wx] == wx:
            tags.append("日辰克")
        if tags:
            lines[i]["wangshuai"] = tags

    # 三合局：三支齐（卦中静爻、动爻、日辰、月建皆可计），且至少一支发动或得日月。
    zhi_owner = {}
    for i in range(6):
        zhi_owner.setdefault(lines[i]["zhi"], []).append(f"{i+1}爻")
    zhi_owner.setdefault(m_zhi, []).append("月建")
    zhi_owner.setdefault(day_zhi, []).append("日辰")
    moving_zhi = {lines[p - 1]["zhi"] for p in ch.moving}
    for trio, wx in SANHE.items():
        if not all(z in zhi_owner for z in trio):
            continue
        # 成局条件：至少一支是动爻，或该支由日辰/月建补足
        backed = any(z in moving_zhi or "月建" in zhi_owner[z]
                     or "日辰" in zhi_owner[z] for z in trio)
        if not backed:
            continue
        pieces = [f"{z}({'/'.join(zhi_owner[z])})" for z in trio]
        rels.append({"type": "三合局", "lines": trio,
                     "detail": f"{trio}合{wx}局：" + "，".join(pieces)})

    ch.relations = rels
    ch.sanhe = [r for r in rels if r["type"] == "三合局"]
    ch.liuhe = [r for r in rels if r["type"] == "六合"]

    # 卦级：反吟（六冲卦变六冲卦）
    if ch.bian_name and ben in LIUCHONG_BIN and bian in LIUCHONG_BIN:
        ch.gua_type.append("反吟")

    # 用神提示
    if category:
        ch.yongshen_hint = YONGSHEN_TABLE.get(category, "")

    # 卦辞
    if guaci_table:
        ch.guaci = guaci_table.get(ch.ben_name, "")
        ch.bian_guaci = guaci_table.get(ch.bian_name, "") if ch.bian_name else ""

    return ch


def format_chart_md(ch: Chart, yao_ci: list = None) -> str:
    """排盘结果转人类可读 markdown。"""
    L = []
    L.append(f"**所问**：{ch.question or '（未填）'}")
    if ch.category:
        L.append(f"**占类**：{ch.category}" + (f" → 用神倾向 {ch.yongshen_hint}" if ch.yongshen_hint else ""))
    if ch.location:
        L.append(f"**地点**：{ch.location}" + (f"（{ch.longitude}°E, {ch.latitude}°N）" if ch.longitude is not None else ""))
    asked = ch.asked_at.replace("T", " ")[:16]
    L.append(f"**起卦（北京时间）**：{asked}" + (" 〔时刻为推定〕" if ch.time_assumed else ""))
    L.append(f"**真太阳时**：{ch.true_solar}（偏移 {ch.tst_offset_min:+.1f} 分）")
    L.append("")
    L.append(f"**四柱**：{ch.year_gz}年 {ch.month_gz}月 {ch.day_gz}日 {ch.hour_gz}时")
    L.append(f"**月建**：{ch.month_zhi}（{ch.month_jie} 后，交节 {ch.month_jie_time}）")
    L.append(f"**日辰**：{ch.day_gz}　**旬空**：{ch.xunkong[0]}{ch.xunkong[1]}（{ch.xun_head}旬）　**太岁**：{ch.tai_sui}")
    L.append("")
    L.append(f"**本卦**：{ch.ben_name}（{ch.ben_gong}宫{ch.ben_gong_wx}）"
             + ("；" + "、".join(ch.gua_type) if ch.gua_type else "")
             + (f"；{ch.hun}" if ch.hun else ""))
    if ch.bian_name:
        L.append(f"**变卦**：{ch.bian_name}（{ch.bian_gong}宫{ch.bian_gong_wx}）")
    L.append(f"**世应**：世 {ch.shi} 爻 / 应 {ch.ying} 爻　**动爻**：{ch.moving or '无'}")
    L.append("")
    L.append(f"爻序：初爻=第1个数 {ch.input_values[0]}，上爻=第6个数 {ch.input_values[5]}；下表按上爻在上、初爻在下排列。")
    L.append("")
    L.append("| 爻 | 阴阳 | 干支 | 五行 | 六亲 | 六神 | 世应 | 旺衰 | 纳音 | 长生 | 标记 | 神煞 |")
    L.append("|---|---|---|---|---|---|---|---|---|---|---|---|")
    for ln in reversed(ch.lines):
        mark = []
        if ln["kong"]:
            mark.append("空")
        mark += ln["marks"]
        if ln["moving"]:
            mark.append("动")
        wshuai = "/".join(ln.get("wangshuai", []))
        L.append("| {pos_name} | {yin_yang}{old_young} | {ganzhi} | {wx} | {qin} | {shen} | {se} | {ws} | {nayin} | {chang_sheng} | {mk} | {ss} |".format(
            **ln,
            se=("世" if ln["shi"] else "应" if ln["ying"] else ""),
            ws=wshuai,
            mk="/".join(mark) if mark else "",
            ss="/".join(ln["shensha"]) if ln["shensha"] else ""))
    if ch.relations:
        L.append("")
        L.append("**爻间关系**：")
        for r in ch.relations:
            L.append(f"- {r['type']}：{r['detail']}（{r['lines']}）"
                     if isinstance(r["lines"], list) else f"- {r['type']}：{r['detail']}")
    if ch.hu_gua_name:
        L.append("")
        L.append(f"**互卦**：{ch.hu_gua_name}（{ch.hu_gua_binary}）")
    if ch.bian_lines:
        L.append("")
        L.append("**变爻六亲**（主口径=变卦宫，备选=本卦宫）：")
        for bl in reversed(ch.bian_lines):
            if bl["changed_here"]:
                L.append(f"- {('初爻','二爻','三爻','四爻','五爻','上爻')[bl['pos']-1]} {bl['ganzhi']}{bl['wx']}：{bl['qin_bian_gong']}（备 {bl['qin_ben_gong']}）")
    if ch.fushen:
        L.append("")
        L.append("**伏神**：")
        for f in ch.fushen:
            L.append(f"- {f['qin']} {f['ganzhi']}{f['wx']} 伏于 {f['pos']} 爻（飞神 {f['fei']}{f['fei_qin']}）")
    if ch.guaci:
        L.append("")
        L.append("**卦辞**（本卦）：")
        L.append("```")
        L.append(ch.guaci)
        L.append("```")
    if yao_ci:
        L.append("")
        L.append("**动爻爻辞**：")
        for y in yao_ci:
            L.append(f"- {y['line']}：{y['text']}")
    if ch.warnings:
        L.append("")
        L.append("**注意**：" + "；".join(ch.warnings))
    return "\n".join(L)
