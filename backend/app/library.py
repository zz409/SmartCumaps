"""Library catalogue seed data and small text helpers."""

from __future__ import annotations

import re

LOAN_DAYS = 14
RENEW_DAYS = 7
MAX_RENEWALS = 1

# (title, author, category, call_number, total_copies, description)
BOOK_SEED = [
    ("活着", "余华", "文学", "I247.57/Yu", 3, "讲述普通人福贵一生的文学作品。"),
    ("百年孤独", "加西亚·马尔克斯", "文学", "I775.45/Mar", 2, "魔幻现实主义文学经典。"),
    ("三体", "刘慈欣", "科幻", "I247.55/Liu", 3, "中国科幻小说代表作。"),
    ("人类简史", "尤瓦尔·赫拉利", "历史", "K02/Har", 2, "从认知革命讲到现代社会的历史读物。"),
    ("围城", "钱钟书", "文学", "I246.5/Qian", 2, "以婚姻与人生为主题的长篇小说。"),
    ("乡土中国", "费孝通", "社会学", "C912.82/Fei", 2, "理解中国传统乡土社会的经典。"),
    ("Python编程：从入门到实践", "Eric Matthes", "计算机", "TP311.56/Mat", 2, "Python 入门与实践教程。"),
    ("算法导论", "Thomas H. Cormen", "计算机", "TP301.6/Cor", 1, "计算机算法经典教材。"),
    ("中国哲学简史", "冯友兰", "哲学", "B2/Feng", 2, "中国哲学史入门读物。"),
    ("明朝那些事儿", "当年明月", "历史", "K248.09/Dang", 2, "通俗历史读物。"),
]


def normalize_book_text(value: str) -> str:
    """Fold punctuation and whitespace for simple Chinese title/author matching."""
    text = re.sub(r"[\s《》〈〉“”\"'：:，,。.！!?？、—\-]", "", value or "")
    return text.lower()
