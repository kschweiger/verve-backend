"""add personal and exercise measurements

Revision ID: efdb24b1485a
Revises: 7293ac0c4447
Create Date: 2026-12-02 08:00:49.237605

"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "efdb24b1485a"
down_revision: Union[str, Sequence[str], None] = "7293ac0c4447"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "exercise_weight_measurements",
        sa.Column("measured_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("exercise_id", sa.Uuid(), nullable=False),
        sa.Column("weight", sa.Float(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.CheckConstraint(
            "weight >= 0 AND weight < 'Infinity'::float8",
            name="ck_exercise_weight_value",
        ),
        sa.ForeignKeyConstraint(["exercise_id"], ["exercises.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_exercise_weight_user_exercise_time",
        "exercise_weight_measurements",
        ["user_id", "exercise_id", "measured_at"],
        unique=False,
    )
    op.create_table(
        "personal_metric_measurements",
        sa.Column("measured_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "kind",
            sa.Enum("BODY_WEIGHT", "CYCLING_FTP", name="personalmetrickind"),
            nullable=False,
        ),
        sa.Column("value", sa.Float(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.CheckConstraint(
            "value > 0 AND value < 'Infinity'::float8", name="ck_personal_metric_value"
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_personal_metric_user_kind_time",
        "personal_metric_measurements",
        ["user_id", "kind", "measured_at"],
        unique=False,
    )
    weight_direction = sa.Enum("LOWER", "HIGHER", name="valuedirection")
    weight_direction.create(op.get_bind(), checkfirst=False)
    op.add_column(
        "exercises",
        sa.Column(
            "weight_direction",
            weight_direction,
            nullable=False,
            server_default="HIGHER",
        ),
    )
    op.alter_column("exercises", "weight_direction", server_default=None)
    # The new column needs a catalog import even after a downgrade and re-upgrade.
    op.execute("DELETE FROM exercise_catalog_sync_state")

    op.add_column(
        "user_settings",
        sa.Column(
            "personal_metric_directions",
            sa.JSON(),
            nullable=False,
            server_default=sa.text(
                """'{"body_weight": "lower", "cycling_ftp": "higher"}'::json"""
            ),
        ),
    )
    op.alter_column("user_settings", "personal_metric_directions", server_default=None)

    for prefix, table in (
        ("personal_metric_measurement", "personal_metric_measurements"),
        ("exercise_weight_measurement", "exercise_weight_measurements"),
    ):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"""
            CREATE POLICY {prefix}_isolation_policy ON {table}
            FOR ALL USING (user_id = current_setting('verve_user.curr_user')::uuid)
        """)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("user_settings", "personal_metric_directions")
    op.drop_column("exercises", "weight_direction")
    op.drop_index(
        "ix_personal_metric_user_kind_time", table_name="personal_metric_measurements"
    )
    op.drop_table("personal_metric_measurements")
    op.drop_index(
        "ix_exercise_weight_user_exercise_time",
        table_name="exercise_weight_measurements",
    )
    op.drop_table("exercise_weight_measurements")
    sa.Enum(name="valuedirection").drop(op.get_bind(), checkfirst=False)
    sa.Enum(name="personalmetrickind").drop(op.get_bind(), checkfirst=False)
