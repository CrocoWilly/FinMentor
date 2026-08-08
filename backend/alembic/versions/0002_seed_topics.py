"""seed the 11 course topics

A data migration (not a schema change): topics are static reference data the
recommender and progress features sort by order_index. Course order is personal
finance first, investment tools second (design doc 5.4). id uses gen_random_uuid()
(pgcrypto, enabled in the Epic 1 init script); timestamps use the DB clock.

Revision ID: 0002
Revises: 0001
Create Date: 2026-07-27
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0002"
down_revision: str | Sequence[str] | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# (slug, name, description, difficulty, order_index)
TOPICS = [
    ("emergency_fund", "緊急預備金",
     "因應突發支出的現金儲備,通常為 3–6 個月生活費。", "beginner", 1),
    ("credit_and_debt", "信用與債務",
     "信用如何運作,以及如何管理與償還債務。", "beginner", 2),
    ("compound_interest", "複利",
     "利息滾入本金後再生利息的累積效果。", "beginner", 3),
    ("risk_and_return", "風險與報酬",
     "報酬與風險之間的取捨關係。", "beginner", 4),
    ("diversification", "分散投資",
     "透過分散標的降低單一資產的風險。", "intermediate", 5),
    ("stocks", "股票",
     "持有公司股份所代表的所有權與風險。", "intermediate", 6),
    ("bonds", "債券",
     "債券作為借貸憑證的運作方式與風險。", "intermediate", 7),
    ("etf", "ETF",
     "在證券交易所買賣、內含一籃子資產的基金。", "intermediate", 8),
    ("mutual_funds", "共同基金",
     "由基金經理人管理的集合投資工具。", "intermediate", 9),
    ("asset_allocation", "資產配置",
     "依目標與風險承受度分配各類資產的比重。", "advanced", 10),
    ("insurance_basics", "保險基礎",
     "保險如何轉移風險,以及其基本類型。", "beginner", 11),
]

_INSERT = sa.text(
    "INSERT INTO topics "
    "(id, slug, name, description, difficulty, order_index, created_at, updated_at) "
    "VALUES (gen_random_uuid(), :slug, :name, :description, :difficulty, :order_index, "
    "now(), now())"
)


def upgrade() -> None:
    for slug, name, description, difficulty, order_index in TOPICS:
        op.execute(
            _INSERT.bindparams(
                slug=slug,
                name=name,
                description=description,
                difficulty=difficulty,
                order_index=order_index,
            )
        )


def downgrade() -> None:
    slugs = tuple(t[0] for t in TOPICS)
    op.execute(sa.text("DELETE FROM topics WHERE slug IN :slugs").bindparams(
        sa.bindparam("slugs", value=slugs, expanding=True)
    ))
