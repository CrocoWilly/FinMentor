"""knowledge base: documents, pages, chunks

Revision ID: 0003
Revises: 0002
Create Date: 2026-10-14

"""
from collections.abc import Sequence

import sqlalchemy as sa
from pgvector.sqlalchemy import Vector
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = '0003'
down_revision: str | Sequence[str] | None = '0002'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

EMBEDDING_DIM = 1024


def upgrade() -> None:
    """Upgrade schema."""
    # docker/postgres/init/001-extensions.sql only runs against POSTGRES_DB on first
    # volume creation, so finmentor_test (created by conftest) never gets the extension.
    # Enabling it here keeps one source of truth and also holds on Supabase.
    op.execute('CREATE EXTENSION IF NOT EXISTS vector')

    op.create_table(
        'documents',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('topic_id', sa.Uuid(), nullable=True),
        sa.Column('title', sa.Text(), nullable=False),
        sa.Column('source_type', sa.String(), nullable=False),
        sa.Column('source_name', sa.Text(), nullable=True),
        sa.Column('file_name', sa.Text(), nullable=False),
        sa.Column('storage_path', sa.Text(), nullable=False),
        sa.Column('mime_type', sa.String(), nullable=True),
        sa.Column('page_count', sa.Integer(), nullable=True),
        sa.Column('file_hash', sa.String(), nullable=False),
        sa.Column('content_hash', sa.String(), nullable=True),
        sa.Column('version', sa.Integer(), server_default='1', nullable=False),
        sa.Column('processing_status', sa.String(), nullable=False),
        sa.Column('processing_error', sa.Text(), nullable=True),
        sa.Column('parser_name', sa.String(), nullable=True),
        sa.Column('parser_version', sa.String(), nullable=True),
        sa.Column('embedding_model', sa.String(), nullable=True),
        sa.Column('embedding_version', sa.String(), nullable=True),
        sa.Column('embedding_dimension', sa.Integer(), nullable=True),
        sa.Column('indexed_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.CheckConstraint("source_type IN ('pdf', 'markdown')", name=op.f('ck_documents_source_type')),
        sa.CheckConstraint("processing_status IN ('uploaded', 'processing', 'completed', 'failed', 'outdated')", name=op.f('ck_documents_processing_status')),
        sa.CheckConstraint('page_count IS NULL OR page_count >= 1', name=op.f('ck_documents_page_count')),
        sa.ForeignKeyConstraint(['topic_id'], ['topics.id'], name=op.f('fk_documents_topic_id_topics'), ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_documents')),
        sa.UniqueConstraint('file_hash', name=op.f('uq_documents_file_hash')),
    )

    op.create_table(
        'document_pages',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('document_id', sa.Uuid(), nullable=False),
        sa.Column('page_number', sa.Integer(), nullable=False),
        sa.Column('raw_text', sa.Text(), nullable=True),
        sa.Column('processing_status', sa.String(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.CheckConstraint('page_number >= 1', name=op.f('ck_document_pages_page_number')),
        sa.CheckConstraint("processing_status IN ('pending', 'completed', 'failed')", name=op.f('ck_document_pages_processing_status')),
        sa.ForeignKeyConstraint(['document_id'], ['documents.id'], name=op.f('fk_document_pages_document_id_documents'), ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_document_pages')),
        sa.UniqueConstraint('document_id', 'page_number', name='uq_document_pages_document_page'),
    )

    op.create_table(
        'document_chunks',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('document_id', sa.Uuid(), nullable=False),
        sa.Column('sequence_index', sa.Integer(), nullable=False),
        sa.Column('chunk_type', sa.String(), server_default='text', nullable=False),
        sa.Column('page_start', sa.Integer(), nullable=True),
        sa.Column('page_end', sa.Integer(), nullable=True),
        sa.Column('section_title', sa.Text(), nullable=True),
        sa.Column('content', sa.Text(), nullable=False),
        sa.Column('token_count', sa.Integer(), nullable=True),
        sa.Column('embedding', Vector(EMBEDDING_DIM), nullable=False),
        sa.Column('embedding_model', sa.String(), nullable=False),
        sa.Column('embedding_version', sa.String(), nullable=True),
        sa.Column('metadata', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.CheckConstraint("chunk_type IN ('text', 'table')", name=op.f('ck_document_chunks_chunk_type')),
        sa.CheckConstraint('page_start IS NULL OR page_end IS NULL OR page_end >= page_start', name=op.f('ck_document_chunks_page_range')),
        sa.ForeignKeyConstraint(['document_id'], ['documents.id'], name=op.f('fk_document_chunks_document_id_documents'), ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_document_chunks')),
        sa.UniqueConstraint('document_id', 'sequence_index', name='uq_document_chunks_document_seq'),
    )
    op.create_index('ix_document_chunks_document_id', 'document_chunks', ['document_id'], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index('ix_document_chunks_document_id', table_name='document_chunks')
    op.drop_table('document_chunks')
    op.drop_table('document_pages')
    op.drop_table('documents')
    # The extension is left in place: other schemas may rely on it, and dropping an
    # extension is not the inverse of CREATE EXTENSION IF NOT EXISTS.
