"""consent records

Revision ID: 0020
Revises: 0019
Create Date: 2026-12-06 23:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0020'
down_revision: Union[str, Sequence[str], None] = '0019'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table('consent_records',
    sa.Column('user_id', sa.Uuid(), nullable=False),
    sa.Column('kind', sa.Enum('terms', 'host_agreement', 'host_party_declaration', 'guest_party_waiver', name='consentkind', native_enum=False, create_constraint=True, length=32, validate_strings=True), nullable=False),
    sa.Column('version', sa.String(length=30), nullable=False),
    sa.Column('text_sha256', sa.String(length=64), nullable=False),
    sa.Column('text', sa.Text(), nullable=False),
    sa.Column('party_id', sa.Uuid(), nullable=True),
    sa.Column('booking_id', sa.Uuid(), nullable=True),
    sa.Column('signed_name', sa.String(length=100), nullable=False),
    sa.Column('accepted_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('ip', sa.String(length=45), nullable=True),
    sa.Column('user_agent', sa.String(length=300), nullable=True),
    sa.Column('answers', sa.JSON(), nullable=False),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['booking_id'], ['bookings.id'], name=op.f('fk_consent_records_booking_id_bookings')),
    sa.ForeignKeyConstraint(['party_id'], ['parties.id'], name=op.f('fk_consent_records_party_id_parties')),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_consent_records_user_id_users')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_consent_records'))
    )
    op.create_index(op.f('ix_consent_records_user_id'), 'consent_records', ['user_id'], unique=False)
    op.create_index('ix_consent_records_party_id', 'consent_records', ['party_id'], unique=False)
    op.create_index('uq_consent_records_party_signature', 'consent_records', ['user_id', 'kind', 'version', 'text_sha256', 'party_id'], unique=True, sqlite_where=sa.text('party_id IS NOT NULL'), postgresql_where=sa.text('party_id IS NOT NULL'))
    op.create_index('uq_consent_records_global_signature', 'consent_records', ['user_id', 'kind', 'version', 'text_sha256'], unique=True, sqlite_where=sa.text('party_id IS NULL'), postgresql_where=sa.text('party_id IS NULL'))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index('uq_consent_records_global_signature', table_name='consent_records', sqlite_where=sa.text('party_id IS NULL'), postgresql_where=sa.text('party_id IS NULL'))
    op.drop_index('uq_consent_records_party_signature', table_name='consent_records', sqlite_where=sa.text('party_id IS NOT NULL'), postgresql_where=sa.text('party_id IS NOT NULL'))
    op.drop_index('ix_consent_records_party_id', table_name='consent_records')
    op.drop_index(op.f('ix_consent_records_user_id'), table_name='consent_records')
    op.drop_table('consent_records')
