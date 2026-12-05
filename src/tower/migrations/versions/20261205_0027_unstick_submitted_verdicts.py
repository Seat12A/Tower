"""Data fix: a submitted verdict whose case is no longer in review goes back to draft.

Before this release, sending a case back from review with ``POST /transitions`` left its
verdict ``submitted``: it could be neither edited, nor submitted again, nor reviewed.
The transition now reverts it; this migration repairs the rows already stuck. Data only,
compatible with the code already deployed.

Revision ID: 0027
Revises: 0026
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0027"
down_revision: str | None = "0026"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        UPDATE case_verdicts AS v
           SET status = 'draft', submitted_at = NULL, updated_at = now()
          FROM cases AS c
         WHERE c.id = v.case_id
           AND v.status = 'submitted'
           AND c.status NOT IN ('reviewing', 'in_review')
        """
    )


def downgrade() -> None:
    # Irreversible data fix: the repaired rows are not told apart from real drafts.
    pass
