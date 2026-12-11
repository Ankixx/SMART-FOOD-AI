"""Phase 6E release lifecycle and immutable CMS revisions.

Revision ID: a6e91c4d8b20
Revises: f3b7c2a91d40
"""
from alembic import op
import sqlalchemy as sa

revision = "a6e91c4d8b20"
down_revision = "f3b7c2a91d40"
branch_labels = depends_on = None


def upgrade():
    with op.batch_alter_table("apk_releases") as batch:
        for name, kind in [("min_android_sdk", sa.Integer()), ("file_path", sa.String(512)),
                           ("file_size_bytes", sa.Integer()), ("sha256_checksum", sa.String(64)),
                           ("released_at", sa.DateTime(timezone=True))]:
            batch.alter_column(name, existing_type=kind, nullable=True)
        batch.add_column(sa.Column("package_name", sa.String(160), nullable=False, server_default=""))
        batch.add_column(sa.Column("status", sa.String(20), nullable=False, server_default="draft"))
        batch.add_column(sa.Column("signature_status", sa.String(20), nullable=False, server_default="unavailable"))
        batch.add_column(sa.Column("certificate_sha256", sa.String(64)))
        batch.add_column(sa.Column("is_debug", sa.Boolean()))
        batch.add_column(sa.Column("is_recommended", sa.Boolean(), nullable=False, server_default=sa.false()))
        batch.add_column(sa.Column("revision", sa.Integer(), nullable=False, server_default="1"))
        batch.add_column(sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()))
    # Preserve legacy records/files but require verification under the new policy.
    op.execute("UPDATE apk_releases SET is_published = false, is_verified = false")
    op.create_index("uq_apk_recommended", "apk_releases", ["is_recommended"], unique=True,
                    postgresql_where=sa.text("is_recommended = true"), sqlite_where=sa.text("is_recommended = 1"))
    with op.batch_alter_table("website_contents") as batch:
        batch.add_column(sa.Column("kind", sa.String(32), nullable=False, server_default="about"))
        batch.add_column(sa.Column("locale", sa.String(8), nullable=False, server_default="en"))
        batch.add_column(sa.Column("status", sa.String(20), nullable=False, server_default="draft"))
        batch.add_column(sa.Column("revision", sa.Integer(), nullable=False, server_default="1"))
        batch.add_column(sa.Column("published_version", sa.Integer()))
        batch.add_column(sa.Column("published_at", sa.DateTime(timezone=True)))
    op.create_table("website_content_revisions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("slug", sa.String(80), sa.ForeignKey("website_contents.slug"), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(160), nullable=False), sa.Column("body", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("slug", "version", name="uq_content_version"))
    op.create_index("ix_website_content_revisions_slug", "website_content_revisions", ["slug"])
    if op.get_bind().dialect.name == "postgresql":
        op.execute("""CREATE FUNCTION prevent_content_revision_mutation() RETURNS trigger LANGUAGE plpgsql AS $$
                   BEGIN RAISE EXCEPTION 'website_content_revisions are immutable'; END; $$""")
        op.execute("""CREATE TRIGGER trg_content_revisions_immutable BEFORE UPDATE OR DELETE ON website_content_revisions
                   FOR EACH ROW EXECUTE FUNCTION prevent_content_revision_mutation()""")


def downgrade():
    # Reverting would discard revision history and restore unsafe publication semantics.
    raise RuntimeError("Restore a verified backup to revert Phase 6E; destructive downgrade is disabled.")
