# 六爻排盘与断卦 Skill

给 OpenClaw 用的六爻助手：**人起卦，脚本排盘，agent 断卦**。

- 排盘只做确定性计算：四柱、真太阳时、月建日辰、纳甲、六亲、六神、世应、伏神、变卦、神煞、纳音、旺衰、旬空月破。
- 断卦由 agent 按知识库流程完成，输出七段报告：盘面 / 取用神 / 吉凶依据链 / 应期 / 反证 / 置信度 / 待验证项。
- 三库分离：`canon/` 知识库、`lessons/` 经验库、`cases/` 案例库；markdown 是唯一真源，SQLite 索引可随时重建。

## 目录

```
skills/liuyao/        OpenClaw Skill 本体（SKILL.md + 排盘脚本 + 节气表）
data/liuyao/          三库与元数据
  canon/              阴阳五行、八卦、纳甲、六亲、旺衰、应期、断卦流程、64 卦卦爻辞
  canon/raw/          《增删卜易》公版原文整理
  lessons/            经验库（默认空，逐步积累）
  cases/              案例库（默认空，一卦一文件）
  meta/               起卦说明、城市经纬度、案例模板
```

## 使用

把两个目录放进 OpenClaw 工作区：

```bash
cp -r skills/liuyao ~/.openclaw/workspace/skills/
cp -r data/liuyao   ~/.openclaw/workspace/data/
```

然后在对话里说「起卦 / 六爻 / 断卦」，skill 会先给填写说明，收齐卦象、时间、所问、经纬度后调用脚本排盘。

## 依赖

- Python 3.10+，仅标准库。
- `vendor/sxtwl` 已内置（Linux x86_64 / CPython 3.10），只用于校验或重新生成节气表；日常排盘不需要。
- 节气表 `scripts/solar_terms_1900_2100.json` 已冻结，覆盖 1900–2100。

## 自检

```bash
python3 skills/liuyao/scripts/selftest.py
```

覆盖日干支、月建边界、64 卦纳甲/世应/卦宫、4096 起卦组合、旬空、伏神、纳音、真太阳时等。

## 说明

- 起卦由用户完成，脚本不会随机生成卦。
- 案例与经验默认不入库；回填真实结果后才参与经验提炼。
- 本项目不含任何个人占卜记录；`cases/`、`lessons/` 初始为空。
