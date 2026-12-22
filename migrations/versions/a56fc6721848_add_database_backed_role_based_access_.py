"""add database-backed role-based access control

Revision ID: a56fc6721848
Revises: a0e17016b53d
Create Date: 2026-12-03 16:14:12.072192

"""

from datetime import datetime, timezone
from typing import Sequence, Union
from uuid import uuid4

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision: str = "a56fc6721848"
down_revision: Union[str, Sequence[str], None] = "a0e17016b53d"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create RBAC tables and migrate existing users."""

    op.create_table(
        "roles",
        sa.Column("name", sa.String(length=50), nullable=False),
        sa.Column("description", sa.String(length=255), nullable=True),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_index(
        op.f("ix_roles_name"),
        "roles",
        ["name"],
        unique=True,
    )

    op.create_table(
        "user_roles",
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("role_id", sa.UUID(), nullable=False),
        sa.Column(
            "assigned_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("assigned_by_id", sa.UUID(), nullable=True),
        sa.ForeignKeyConstraint(
            ["assigned_by_id"],
            ["users.id"],
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["role_id"],
            ["roles.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("user_id", "role_id"),
    )

    # Generate stable role IDs for this migration execution.
    customer_role_id = uuid4()
    admin_role_id = uuid4()

    now = datetime.now(timezone.utc)

    roles_table = sa.table(
        "roles",
        sa.column("id", sa.UUID()),
        sa.column("name", sa.String()),
        sa.column("description", sa.String()),
        sa.column("created_at", sa.DateTime(timezone=True)),
        sa.column("updated_at", sa.DateTime(timezone=True)),
    )

    op.bulk_insert(
        roles_table,
        [
            {
                "id": customer_role_id,
                "name": "CUSTOMER",
                "description": "Standard customer account.",
                "created_at": now,
                "updated_at": now,
            },
            {
                "id": admin_role_id,
                "name": "ADMIN",
                "description": "Administrator with elevated privileges.",
                "created_at": now,
                "updated_at": now,
            },
        ],
    )

    # Preserve existing authorization assignments before removing
    # the legacy is_superuser column.
    user_roles_table = sa.table(
        "user_roles",
        sa.column("user_id", sa.UUID()),
        sa.column("role_id", sa.UUID()),
        sa.column("assigned_by_id", sa.UUID()),
    )

    connection = op.get_bind()

    users_table = sa.table(
        "users",
        sa.column("id", sa.UUID()),
        sa.column("is_superuser", sa.Boolean()),
    )

    admin_users = sa.select(
        users_table.c.id,
        sa.literal(admin_role_id, type_=sa.UUID()),
        sa.cast(sa.null(), sa.UUID()),
    ).where(users_table.c.is_superuser.is_(True))

    customer_users = sa.select(
        users_table.c.id,
        sa.literal(customer_role_id, type_=sa.UUID()),
        sa.cast(sa.null(), sa.UUID()),
    ).where(users_table.c.is_superuser.is_(False))

    connection.execute(
        sa.insert(user_roles_table).from_select(
            ["user_id", "role_id", "assigned_by_id"],
            admin_users,
        )
    )

    connection.execute(
        sa.insert(user_roles_table).from_select(
            ["user_id", "role_id", "assigned_by_id"],
            customer_users,
        )
    )

    op.drop_column("users", "is_superuser")


def downgrade() -> None:
    """Restore the legacy is_superuser column and remove RBAC tables."""

    op.add_column(
        "users",
        sa.Column(
            "is_superuser",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
    )

    connection = op.get_bind()

    connection.execute(
        sa.text(
            """
            UPDATE users
            SET is_superuser = EXISTS (
                SELECT 1
                FROM user_roles
                JOIN roles ON roles.id = user_roles.role_id
                WHERE user_roles.user_id = users.id
                  AND roles.name = 'ADMIN'
            )
            """
        )
    )

    op.drop_table("user_roles")
    op.drop_index(op.f("ix_roles_name"), table_name="roles")
    op.drop_table("roles")

    op.alter_column("users", "is_superuser", server_default=None)
