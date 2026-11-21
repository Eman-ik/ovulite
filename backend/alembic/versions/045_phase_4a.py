"""Phase 4a: accounts and data entry (SRS FR1.11, FR1.18, FR2.1, FR2.7, FR2.12; DEC-130).

* FR1.11: one account per email address whatever its letter case: a unique index on lower(email). Refused while two
  accounts share one (it names how many), never merged.
* FR1.18: an administrator's approval or refusal of a sign-up keeps its note, who and when, on the membership.
* FR2.1: donors have a farm. The importer used to write a laboratory donor's farm into its tag ("018 (Aziz Amin Dairy
  Farm)") because the table had none; such a tag is split back into the tag as written and the farm, but only where
  the farm part names a farm already recorded (a site or a recipient's farm) and the split collides with no donor.
  The unique constraint on (organization, tag) becomes one on (organization, tag, farm).
* FR2.7: `previous_tags`, an animal's earlier tags, written when a tag is changed.
* FR2.12: `controlled_list_items` (culture media, semen suppliers), seeded with every value already recorded, so
  nothing recorded is refused; `sires.semen_supplier`; the laboratory or site of an IVM and an IVF batch.

Revision ID: 045_phase_4a
Revises: 044_submission_keys
"""

import sqlalchemy as sa
from alembic import op

revision = "045_phase_4a"
down_revision = "044_submission_keys"
branch_labels = None
depends_on = None

SPLIT = r"^(.+) \((.+)\)$"


def upgrade() -> None:
    bind = op.get_bind()

    # FR1.11
    shared = bind.execute(sa.text("SELECT count(*) FROM (SELECT lower(email) FROM users WHERE email IS NOT NULL "
                                  "GROUP BY lower(email) HAVING count(*) > 1) AS twice")).scalar()
    if shared:
        raise RuntimeError(f"{shared} email address(es) are used by more than one account (in some letter case); an "
                           "administrator must change them first (SRS FR1.11). Nothing was changed.")
    op.create_index("uq_users_email_lower", "users", [sa.text("lower(email)")], unique=True,
                    postgresql_where=sa.text("email IS NOT NULL"))

    # FR1.18
    op.add_column("organization_memberships", sa.Column("decision_note", sa.Text(), nullable=True))
    op.add_column("organization_memberships", sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("organization_memberships", sa.Column("decided_by_user_id", sa.Integer(), nullable=True))
    op.create_foreign_key("fk_memberships_decided_by", "organization_memberships", "users",
                          ["decided_by_user_id"], ["user_id"])

    # FR2.1. The old (organization, tag) rule goes first: a tag reused at two farms ("600 (A)", "600 (B)") becomes the
    # same tag twice, which only the new (organization, tag, farm) rule allows.
    op.add_column("donors", sa.Column("farm_location", sa.String(200), nullable=True))
    op.drop_constraint("uq_donors_org_tag_id", "donors", type_="unique")
    bind.execute(sa.text(f"""
        WITH known AS (
            SELECT organization_id, name AS farm FROM laboratories
            UNION SELECT organization_id, farm_location FROM recipients WHERE farm_location IS NOT NULL
        ), split AS (
            SELECT d.donor_id, d.organization_id, regexp_replace(d.tag_id, '{SPLIT}', '\\1') AS tag,
                   regexp_replace(d.tag_id, '{SPLIT}', '\\2') AS farm
            FROM donors d WHERE d.tag_id ~ '{SPLIT}' AND d.farm_location IS NULL
        ), safe AS (
            SELECT s.* FROM split s
            WHERE EXISTS (SELECT 1 FROM known k WHERE k.organization_id = s.organization_id AND k.farm = s.farm)
              AND NOT EXISTS (SELECT 1 FROM donors o WHERE o.organization_id = s.organization_id AND o.donor_id <> s.donor_id
                              AND o.tag_id = s.tag AND coalesce(o.farm_location, '') = s.farm)
        )
        UPDATE donors SET tag_id = safe.tag, farm_location = safe.farm FROM safe WHERE donors.donor_id = safe.donor_id
    """))
    op.create_index("uq_donors_org_tag_farm", "donors",
                    ["organization_id", "tag_id", sa.text("coalesce(farm_location, '')")], unique=True)

    # FR2.7
    op.create_table(
        "previous_tags",
        sa.Column("previous_tag_id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.organization_id"), nullable=False),
        sa.Column("record_type", sa.String(20), nullable=False),
        sa.Column("record_id", sa.Integer(), nullable=False),
        sa.Column("tag", sa.String(50), nullable=False),
        sa.Column("replaced_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("replaced_by_user_id", sa.Integer(), sa.ForeignKey("users.user_id"), nullable=True),
        sa.CheckConstraint("record_type IN ('recipient', 'donor')", name="ck_previous_tags_record_type"),
    )
    op.create_index("ix_previous_tags_organization_id", "previous_tags", ["organization_id"])
    op.create_index("ix_previous_tags_lookup", "previous_tags", ["organization_id", "record_type", "tag"])

    # FR2.12
    op.create_table(
        "controlled_list_items",
        sa.Column("item_id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.organization_id"), nullable=False),
        sa.Column("list_name", sa.String(40), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("list_name IN ('culture_medium', 'semen_supplier')", name="ck_controlled_list_name"),
    )
    op.create_index("ix_controlled_list_items_organization_id", "controlled_list_items", ["organization_id"])
    op.create_index("uq_controlled_list_item", "controlled_list_items",
                    ["organization_id", "list_name", sa.text("lower(name)")], unique=True)
    bind.execute(sa.text("""
        INSERT INTO controlled_list_items (organization_id, list_name, name)
        SELECT DISTINCT ON (organization_id, lower(trim(v))) organization_id, 'culture_medium', trim(v) FROM (
            SELECT organization_id, medium AS v FROM ivm_batches
            UNION ALL SELECT organization_id, culture_media FROM ivf_batches
            UNION ALL SELECT organization_id, fertilization_medium FROM ivf_batches) AS media
        WHERE v IS NOT NULL AND trim(v) <> ''
        ORDER BY organization_id, lower(trim(v)), trim(v)
    """))
    op.add_column("sires", sa.Column("semen_supplier", sa.String(120), nullable=True))
    for table in ("ivm_batches", "ivf_batches"):
        op.add_column(table, sa.Column("laboratory_id", sa.Integer(), nullable=True))
        op.create_foreign_key(f"fk_{table}_laboratory", table, "laboratories", ["laboratory_id"], ["laboratory_id"])
        op.create_index(f"ix_{table}_laboratory_id", table, ["laboratory_id"])


def downgrade() -> None:
    bind = op.get_bind()
    for table in ("ivm_batches", "ivf_batches"):
        op.drop_index(f"ix_{table}_laboratory_id", table_name=table)
        op.drop_constraint(f"fk_{table}_laboratory", table, type_="foreignkey")
        op.drop_column(table, "laboratory_id")
    op.drop_column("sires", "semen_supplier")
    op.drop_table("controlled_list_items")
    op.drop_table("previous_tags")
    # Donors with a farm get it back in their tag, as the importer wrote it, so (organization, tag) is unique again.
    clash = bind.execute(sa.text("SELECT count(*) FROM (SELECT organization_id, tag_id FROM donors WHERE farm_location IS "
                                 "NULL GROUP BY 1, 2 HAVING count(*) > 1) AS twice")).scalar()
    if clash:
        raise RuntimeError("Donors share a tag with no farm; below 045 they cannot be told apart. Nothing was changed.")
    op.drop_index("uq_donors_org_tag_farm", table_name="donors")
    bind.execute(sa.text("UPDATE donors SET tag_id = tag_id || ' (' || farm_location || ')' WHERE farm_location IS NOT NULL"))
    op.create_unique_constraint("uq_donors_org_tag_id", "donors", ["organization_id", "tag_id"])
    op.drop_column("donors", "farm_location")
    op.drop_constraint("fk_memberships_decided_by", "organization_memberships", type_="foreignkey")
    for column in ("decided_by_user_id", "decided_at", "decision_note"):
        op.drop_column("organization_memberships", column)
    op.drop_index("uq_users_email_lower", table_name="users")
