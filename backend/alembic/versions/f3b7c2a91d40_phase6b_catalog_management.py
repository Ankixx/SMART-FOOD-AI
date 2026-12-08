"""Phase 6B additive catalog and knowledge-base management fields.

Revision ID: f3b7c2a91d40
Revises: d49fb90d80e1
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy import Text
from sqlalchemy.dialects import postgresql


revision: str = "f3b7c2a91d40"
down_revision: Union[str, None] = "d49fb90d80e1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


json_list = sa.JSON().with_variant(postgresql.JSONB(astext_type=Text()), "postgresql")


def upgrade() -> None:
    op.add_column("products", sa.Column("image_url", sa.String(length=512), nullable=True))
    op.add_column("products", sa.Column("allergens", json_list, server_default=sa.text("'[]'"), nullable=False))
    op.add_column("products", sa.Column("additives", json_list, server_default=sa.text("'[]'"), nullable=False))
    op.add_column("products", sa.Column("data_sources", json_list, server_default=sa.text("'[]'"), nullable=False))
    op.add_column("products", sa.Column("is_archived", sa.Boolean(), server_default=sa.false(), nullable=False))

    op.add_column("ingredients", sa.Column("allergen_associations", json_list, server_default=sa.text("'[]'"), nullable=False))
    op.add_column("ingredients", sa.Column("evidence_references", json_list, server_default=sa.text("'[]'"), nullable=False))
    op.add_column("ingredients", sa.Column("verification_status", sa.String(length=32), server_default="provisional", nullable=False))
    op.add_column("ingredients", sa.Column("is_archived", sa.Boolean(), server_default=sa.false(), nullable=False))

    op.add_column("additives", sa.Column("alternative_names", json_list, server_default=sa.text("'[]'"), nullable=False))
    op.add_column("additives", sa.Column("dietary_considerations", json_list, server_default=sa.text("'[]'"), nullable=False))
    op.add_column("additives", sa.Column("e_code", sa.String(length=32), nullable=True))
    op.add_column("additives", sa.Column("evidence_references", json_list, server_default=sa.text("'[]'"), nullable=False))
    op.add_column("additives", sa.Column("verification_status", sa.String(length=32), server_default="provisional", nullable=False))
    op.add_column("additives", sa.Column("is_archived", sa.Boolean(), server_default=sa.false(), nullable=False))

    op.add_column("allergen_references", sa.Column("category", sa.String(length=80), nullable=True))
    op.add_column("allergen_references", sa.Column("associated_ingredients", json_list, server_default=sa.text("'[]'"), nullable=False))
    op.add_column("allergen_references", sa.Column("explicit_declarations", json_list, server_default=sa.text("'[]'"), nullable=False))
    op.add_column("allergen_references", sa.Column("precautionary_declarations", json_list, server_default=sa.text("'[]'"), nullable=False))
    op.add_column("allergen_references", sa.Column("evidence_references", json_list, server_default=sa.text("'[]'"), nullable=False))
    op.add_column("allergen_references", sa.Column("verification_status", sa.String(length=32), server_default="provisional", nullable=False))
    op.add_column("allergen_references", sa.Column("is_archived", sa.Boolean(), server_default=sa.false(), nullable=False))

    op.add_column("nutrition_corrections", sa.Column("unit", sa.String(length=16), nullable=True))
    op.add_column("nutrition_corrections", sa.Column("basis", sa.String(length=32), nullable=True))
    op.add_column("nutrition_corrections", sa.Column("evidence_paths", json_list, server_default=sa.text("'[]'"), nullable=False))
    op.add_column("nutrition_corrections", sa.Column("review_reason", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("nutrition_corrections", "review_reason")
    op.drop_column("nutrition_corrections", "evidence_paths")
    op.drop_column("nutrition_corrections", "basis")
    op.drop_column("nutrition_corrections", "unit")
    op.drop_column("allergen_references", "is_archived")
    op.drop_column("allergen_references", "verification_status")
    op.drop_column("allergen_references", "evidence_references")
    op.drop_column("allergen_references", "precautionary_declarations")
    op.drop_column("allergen_references", "explicit_declarations")
    op.drop_column("allergen_references", "associated_ingredients")
    op.drop_column("allergen_references", "category")
    op.drop_column("additives", "is_archived")
    op.drop_column("additives", "verification_status")
    op.drop_column("additives", "evidence_references")
    op.drop_column("additives", "e_code")
    op.drop_column("additives", "dietary_considerations")
    op.drop_column("additives", "alternative_names")
    op.drop_column("ingredients", "is_archived")
    op.drop_column("ingredients", "verification_status")
    op.drop_column("ingredients", "evidence_references")
    op.drop_column("ingredients", "allergen_associations")
    op.drop_column("products", "is_archived")
    op.drop_column("products", "data_sources")
    op.drop_column("products", "additives")
    op.drop_column("products", "allergens")
    op.drop_column("products", "image_url")
