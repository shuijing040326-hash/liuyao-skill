# 六爻三库

`markdown 是唯一真源`，`index.db` 是 SQLite 重建索引（可随时删除）。

## 目录
- `canon/` 知识库 —— 阴阳五行、八卦六十四卦、纳甲、六亲六神世应、旺衰旬空月破、冲合刑害、应期、取用神、神煞、断卦流程；`guaci.json` 为 64 卦卦辞/彖/象/爻辞全文。
- `cases/` 案例库 —— 一卦一文件，`YYYYMMDD-HHMMSS-问题.md`。frontmatter 记录输入与结果状态，正文为盘面 + 断卦 + 应验回填。
- `lessons/` 经验库 —— 一条一文件，必须挂 `source_cases`（已结案案例 id）与 `confidence`。

## 常用命令（在 skills/liuyao/scripts 下）
```bash
python3 liuyao.py cast --values 6,7,8,7,9,8 --time "2026-11-22 01:30" --lng 116.4 --lat 39.9 --save
python3 liuyao_index.py rebuild          # 重建索引
python3 liuyao_index.py search 用神 月破  # 全文检索
```

## 索引结构
| 表 | 内容 |
|---|---|
| `hexagram` | 64 卦：卦名 / 卦码 / 卦宫 / 全文 |
| `doc` | 所有 md 文档（kind=canon/lesson/case） |
| `doc_fts` | FTS5 全文索引（CJK 逐字切分） |
| `case_meta` | 案例元数据（时间/问题/占类/本卦变卦/状态/结果） |
| `lesson_meta` | 经验元数据（适用条件/置信度/状态/来源案例） |

## 案例生命周期
`open`（已断卦待验证） → `closed`（已回填）。只有 `closed` 案例参与经验提炼。
