#!/usr/bin/env python3
"""
自检：历法 / 纳甲 / 六亲 / 世应 / 卦宫 / 旬空 / 六冲六合 / 伏神。
跑法：python3 selftest.py [-v]
"""

from __future__ import annotations

import itertools
import sys
import os
from datetime import datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import liuyao_core as C  # noqa: E402

FAIL = []


def check(name, got, want):
    if got != want:
        FAIL.append(f"{name}: got {got!r}, want {want!r}")
        return False
    return True


def test_xunkong():
    expect = {0: "戌亥", 10: "申酉", 20: "午未", 30: "辰巳", 40: "寅卯", 50: "子丑"}
    for i, want in expect.items():
        check(f"旬空 {C.gz_name(i)}", "".join(C.xunkong(i)), want)
    # 庚子日属甲午旬 -> 空辰巳
    gz = C.day_ganzhi_index(2026, 11, 22)
    check("庚子日空亡", "".join(C.xunkong(gz)), "辰巳")


def test_palace():
    table = C._PALACE_TABLE
    check("八宫表 64 卦", len(table), 64)
    check("与卦名表一致", set(table), set(C.GUA64))
    # 经典卦位
    for b, gong, shi, ying in [
        ("111111", "乾", 6, 3), ("000000", "坤", 6, 3),
        ("011111", "乾", 1, 4), ("000111", "乾", 3, 6),
        ("000101", "乾", 4, 1), ("111101", "乾", 3, 6),
        ("110110", "兑", 6, 3), ("001110", "兑", 3, 6),
    ]:
        g, s, y, _h = C.gua_gong_and_shi(b)
        check(f"{C.GUA64[b]} 宫", g, gong)
        check(f"{C.GUA64[b]} 世", s, shi)
        check(f"{C.GUA64[b]} 应", y, ying)
    # 世位分布：每宫八卦 -> 6,1,2,3,4,5,4,3
    from collections import Counter
    dist = Counter(v[1] for v in table.values())
    check("世位分布", dict(dist), {6: 8, 1: 8, 2: 8, 3: 16, 4: 16, 5: 8})


REF_NAJIA = {
    "乾": ("甲", "子寅辰", "壬", "午申戌"), "兑": ("丁", "巳卯丑", "丁", "亥酉未"),
    "离": ("己", "卯丑亥", "己", "酉未巳"), "震": ("庚", "子寅辰", "庚", "午申戌"),
    "巽": ("辛", "丑亥酉", "辛", "未巳卯"), "坎": ("戊", "寅辰午", "戊", "申戌子"),
    "艮": ("丙", "辰午申", "丙", "戌子寅"), "坤": ("乙", "未巳卯", "癸", "丑亥酉"),
}


def test_najia():
    for bits in itertools.product("01", repeat=6):
        b = "".join(bits)
        nei, wai = C.trigram_of(b[:3]), C.trigram_of(b[3:])
        ref = ([REF_NAJIA[nei][0] + z for z in REF_NAJIA[nei][1]] +
               [REF_NAJIA[wai][2] + z for z in REF_NAJIA[wai][3]])
        check(f"纳甲 {b}", [g + z for g, z in C.najia_lines(b)], ref)


def test_liuqin():
    cases = [
        ("木", "火", "子孙"), ("木", "土", "妻财"), ("木", "金", "官鬼"),
        ("木", "水", "父母"), ("木", "木", "兄弟"),
        ("金", "木", "妻财"), ("水", "木", "子孙"), ("土", "木", "官鬼"),
        ("火", "木", "父母"),
    ]
    for a, b, want in cases:
        check(f"六亲 {a}/{b}", C.liuqin(a, b), want)


def test_gua_type():
    check("乾六冲", "六冲" in C._gua_type("111111"), True)
    check("坤六冲", "六冲" in C._gua_type("000000"), True)
    check("大壮六冲", "六冲" in C._gua_type("111100"), True)
    check("无妄六冲", "六冲" in C._gua_type("100111"), True)
    check("否六合", "六合" in C._gua_type("000111"), True)
    check("泰六合", "六合" in C._gua_type("111000"), True)
    check("困非六冲", "六冲" not in C._gua_type("010110"), True)


def test_fushen():
    # 天风姤（乾宫），妻财不上卦，伏于二爻甲寅木
    vals = [8, 7, 7, 7, 7, 7]
    ch = C.cast(vals, datetime(2026, 11, 22, 1, 30), "test")
    check("姤卦名", ch.ben_name, "天风姤")
    check("姤伏神数", len(ch.fushen), 1)
    if ch.fushen:
        f = ch.fushen[0]
        check("姤伏神六亲", f["qin"], "妻财")
        check("姤伏神干支", f["ganzhi"], "甲寅")
        check("姤伏神位", f["pos"], 2)


def test_input_direction():
    """爻序方向：values[0] 必须是初爻（最下），不是上爻。

    用两串互为镜像的数字验证——方向搞反时两卦会互换。
    """
    import datetime as _dt
    t = _dt.datetime(2026, 11, 22, 2, 30)

    # 初阳、上五阴 -> 地雷复（下震 100）
    a = C.cast([7, 8, 8, 8, 8, 8], t, "x")
    check("初阳上五阴 = 地雷复", a.ben_name, "地雷复")
    check("地雷复下卦 = 震", C.trigram_of(a.ben_binary[:3]), "震")
    check("复卦初爻为阳", a.lines[0]["yin_yang"], "阳")
    check("复卦上爻为阴", a.lines[5]["yin_yang"], "阴")

    # 初阴、上五阳 -> 天风姤（下巽 011）
    b = C.cast([8, 7, 7, 7, 7, 7], t, "x")
    check("初阴上五阳 = 天风姤", b.ben_name, "天风姤")
    check("天风姤下卦 = 巽", C.trigram_of(b.ben_binary[:3]), "巽")
    check("姤卦初爻为阴", b.lines[0]["yin_yang"], "阴")
    check("姤卦上爻为阳", b.lines[5]["yin_yang"], "阳")

    # 整数索引与爻位名必须一一对应
    for i in range(6):
        check(f"lines[{i}] 是第{i+1}爻", C.cast([7] * 6, t, "x").lines[i]["pos"], i + 1)

    # 泽水困的纳甲落位：初爻戊寅、上爻丁未
    h = C.cast([6, 7, 8, 7, 9, 8], t, "x")
    check("困卦名", h.ben_name, "泽水困")
    check("困卦初爻纳甲", h.lines[0]["ganzhi"], "戊寅")
    check("困卦上爻纳甲", h.lines[5]["ganzhi"], "丁未")


def test_nayin():
    for gz, want in [("甲子", "海中金"), ("丙寅", "炉中火"), ("戊辰", "大林木"),
                     ("庚午", "路旁土"), ("壬申", "剑锋金"), ("甲戌", "山头火")]:
        idx = C.ganzhi_index(C.GAN.index(gz[0]), C.ZHI.index(gz[1]))
        check(f"纳音 {gz}", C.nayin_of(idx), want)


def test_calendar_deterministic():
    # 同一天不同时刻，日柱不变；跨日变化
    d1 = C.day_ganzhi_index(2026, 11, 22)
    d2 = C.day_ganzhi_index(2026, 11, 23)
    check("日柱递进", (d2 - d1) % 60, 1)
    # 年干支以立春换年
    check("2026-02-01 属乙巳", C.gz_name(C.year_ganzhi_index(2026, 2, 1)), "乙巳")
    check("2026-02-06 属丙午", C.gz_name(C.year_ganzhi_index(2026, 2, 6)), "丙午")


def test_all_combinations():
    errs = 0
    for combo in itertools.product([6, 7, 8, 9], repeat=6):
        try:
            C.cast(list(combo), datetime(2026, 11, 22, 1, 30), "x")
        except Exception as e:  # noqa: BLE001
            errs += 1
            if errs < 3:
                FAIL.append(f"组合 {combo}: {e!r}")
    check("4096 组合无异常", errs, 0)


def test_true_solar_time():
    # 经度差 (lng-120)*4 分钟，再叠加均时差。11/22 均时差约 +13 分。
    t = datetime(2026, 11, 22, 12, 0)
    tst, off = C.true_solar_time(t, 116.41)
    check("北京偏移约 -1.4 分", -2 < off < -1, True)
    _, off2 = C.true_solar_time(t, 113.26)
    check("广州偏移约 -14 分", -15 < off2 < -13, True)
    check("均时差 11/3 约 +16.4", 15.5 < C.equation_of_time_minutes(
        datetime(2026, 11, 3, 12)) < 17.5, True)
    check("均时差 2/11 约 -14", -15 < C.equation_of_time_minutes(
        datetime(2026, 2, 11, 12)) < -13, True)


def main():
    verbose = "-v" in sys.argv
    tests = [v for k, v in list(globals().items()) if k.startswith("test_") and callable(v)]
    for t in tests:
        t()
        if verbose:
            print(f"  ran {t.__name__}", "OK" if not FAIL else "")
    if FAIL:
        print(f"\n失败 {len(FAIL)} 项：")
        for f in FAIL[:40]:
            print("  -", f)
        return 1
    print(f"全部通过（{len(tests)} 组测试）。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
