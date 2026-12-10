"""纯领域逻辑：选词候选与权重，不依赖 UI、文件或数据库。

这些函数可直接单测，便于后续替换学习策略而不触碰存储与界面。
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Candidate:
    id: int
    english: str
    meaning: str
    mastered: bool = False
    priority: bool = False

    @classmethod
    def from_row(cls, row):
        return cls(*row[:5])


def active_candidates(rows, last_id=None):
    """过滤已标熟词条，并尽量避免连续展示同一个词条。"""
    words = [row for row in rows if not row[3]]
    if last_id is not None:
        others = [row for row in words if row[0] != last_id]
        return others or words
    return words


def priority_weights(rows, counts=None, priority_bonus=3, base=1):
    """重点词权重加倍，展示次数按 1/(base+count) 衰减。"""
    counts = counts if counts is not None else [0] * len(rows)
    return [(priority_bonus if row[4] else 1) / (base + count)
            for row, count in zip(rows, counts)]
