"""phase6_emergency_constraint_sync

Revision ID: ba7d0d2c9a76
Revises: 43b341839176
Create Date: 2026-12-12
"""
from alembic import op
import sqlalchemy as sa


revision = "ba7d0d2c9a76"
down_revision = "43b341839176"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    unique_names = {item.get("name") for item in inspector.get_unique_constraints("emergency_cases")}
    foreign_key_names = {item.get("name") for item in inspector.get_foreign_keys("emergency_cases")}
    need_unique = "uq_emergency_hospital_case" not in unique_names
    need_nurse_fk = "fk_emergency_assigned_nurse" not in foreign_key_names
    need_admission_fk = "fk_emergency_converted_admission" not in foreign_key_names
    if need_unique or need_nurse_fk or need_admission_fk:
        with op.batch_alter_table("emergency_cases") as batch_op:
            if need_unique:
                batch_op.create_unique_constraint("uq_emergency_hospital_case", ["hospital_id", "case_number"])
            if need_nurse_fk:
                batch_op.create_foreign_key("fk_emergency_assigned_nurse", "users", ["assigned_nurse_id"], ["id"], ondelete="SET NULL")
            if need_admission_fk:
                batch_op.create_foreign_key("fk_emergency_converted_admission", "ipd_admissions", ["converted_admission_id"], ["id"], ondelete="SET NULL")


def downgrade() -> None:
    # This compatibility migration keeps constraints already present from phase four.
    pass
