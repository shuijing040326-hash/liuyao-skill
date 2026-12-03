#!/usr/bin/env bash
# 数据目录自动提交：在案例回填 / 经验入库后调用
set -e
cd "$(dirname "$0")/.."
git add -A
if git diff --cached --quiet; then
  exit 0
fi
git -c user.email=liuyao@local -c user.name="liuyao-skill" commit -q -m "${1:-知识库更新 $(date +%F\ %H:%M)}"
echo "committed: $(git log --oneline -1)"
