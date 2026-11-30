"""Allow multiple active tickets for a user and run during test mode.

Revision ID: 20261130_multi_ticket
Revises: 20261019_notifications
"""
from alembic import op
import sqlalchemy as sa


revision = "20261130_multi_ticket"
down_revision = "20261019_notifications"
branch_labels = None
depends_on = None

ACTIVE_TICKET_STATUSES = "'paid_pending_route', 'reserved', 'assigned', 'used'"


def upgrade():
    op.drop_index("uq_tickets_user_run_active", table_name="tickets")
    op.create_index(
        "ix_tickets_user_run_lookup",
        "tickets",
        ["user_id", "service_date", "session_id", "trip_type", "status"],
        unique=False,
    )


def downgrade():
    bind = op.get_bind()
    duplicate = bind.execute(
        sa.text(
            f"""
            SELECT 1
            FROM tickets
            WHERE status IN ({ACTIVE_TICKET_STATUSES})
            GROUP BY user_id, service_date, session_id, trip_type
            HAVING COUNT(*) > 1
            LIMIT 1
            """
        )
    ).first()
    if duplicate:
        raise RuntimeError(
            "Cannot restore the one-ticket index while duplicate active tickets exist. "
            "Remove or cancel duplicates before downgrading this migration."
        )

    op.drop_index("ix_tickets_user_run_lookup", table_name="tickets")
    op.create_index(
        "uq_tickets_user_run_active",
        "tickets",
        ["user_id", "service_date", "session_id", "trip_type"],
        unique=True,
        postgresql_where=sa.text(f"status IN ({ACTIVE_TICKET_STATUSES})"),
    )
