"""multi-organization clinic registration

Revision ID: c2b91e4a6d10
Revises: 106420ae3936
"""
from alembic import op
import sqlalchemy as sa


revision = "c2b91e4a6d10"
down_revision = "106420ae3936"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("hospitals", sa.Column("organization_type", sa.String(16), server_default="hospital", nullable=False))
    op.add_column("hospitals", sa.Column("clinic_type", sa.String(80), server_default="", nullable=False))
    op.add_column("hospitals", sa.Column("logo_url", sa.String(500), server_default="", nullable=False))
    op.add_column("hospitals", sa.Column("owner_name", sa.String(160), server_default="", nullable=False))
    op.add_column("hospitals", sa.Column("doctor_name", sa.String(160), server_default="", nullable=False))
    op.add_column("hospitals", sa.Column("medical_registration_number", sa.String(80), server_default="", nullable=False))
    op.add_column("hospitals", sa.Column("specialization", sa.String(100), server_default="", nullable=False))
    op.add_column("hospitals", sa.Column("mobile", sa.String(30), server_default="", nullable=False))
    op.add_column("hospitals", sa.Column("email", sa.String(254), server_default="", nullable=False))
    op.add_column("hospitals", sa.Column("address", sa.Text(), server_default="", nullable=False))
    op.add_column("hospitals", sa.Column("postal_code", sa.String(12), server_default="", nullable=False))
    op.add_column("hospitals", sa.Column("consultation_timings", sa.String(200), server_default="", nullable=False))
    op.add_column("hospitals", sa.Column("working_days", sa.JSON(), server_default=sa.text("'[]'"), nullable=False))
    op.add_column("hospitals", sa.Column("available_services", sa.JSON(), server_default=sa.text("'[]'"), nullable=False))
    op.add_column("hospitals", sa.Column("contact_number", sa.String(30), server_default="", nullable=False))
    op.add_column("hospitals", sa.Column("features", sa.JSON(), server_default=sa.text("'{}'"), nullable=False))
    op.add_column("users", sa.Column("verified", sa.Boolean(), server_default=sa.true(), nullable=False))
    op.add_column("users", sa.Column("terms_accepted_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index(
        "uq_user_hospital_phone",
        "users",
        ["hospital_id", "phone"],
        unique=True,
        sqlite_where=sa.text("phone <> ''"),
        postgresql_where=sa.text("phone <> ''"),
    )


def downgrade() -> None:
    op.drop_index("uq_user_hospital_phone", table_name="users")
    op.drop_column("users", "terms_accepted_at")
    op.drop_column("users", "verified")
    for name in (
        "features",
        "contact_number",
        "available_services",
        "working_days",
        "consultation_timings",
        "postal_code",
        "address",
        "email",
        "mobile",
        "specialization",
        "medical_registration_number",
        "doctor_name",
        "owner_name",
        "logo_url",
        "clinic_type",
        "organization_type",
    ):
        op.drop_column("hospitals", name)
