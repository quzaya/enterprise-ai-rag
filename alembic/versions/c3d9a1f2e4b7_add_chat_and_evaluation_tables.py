"""add chat and evaluation tables

Revision ID: c3d9a1f2e4b7
Revises: 68f81b8fafde
Create Date: 2026-08-03 00:00:00.000000

说明：chat_sessions / chat_messages / evaluation_* 此前由 create_db.py（create_all）
创建，未纳入迁移管理。本迁移使用 has_table 判断，兼容"旧库已建表"与"新库全新建表"
两种场景。
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "c3d9a1f2e4b7"
down_revision: Union[str, Sequence[str], None] = "68f81b8fafde"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _has_table(name: str) -> bool:
    """检查目标数据库是否已存在指定表"""
    return sa.inspect(op.get_bind()).has_table(name)


def upgrade() -> None:
    """Upgrade schema."""
    if not _has_table("chat_sessions"):
        op.create_table(
            "chat_sessions",
            sa.Column("id", sa.Integer(), primary_key=True, index=True),
            sa.Column("kb_id", sa.Integer(), sa.ForeignKey("knowledge_bases.id"), nullable=False),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
            sa.Column("title", sa.String(length=200), nullable=True),
            sa.Column("created_at", sa.DateTime(), server_default=sa.text("(CURRENT_TIMESTAMP)"), nullable=True),
            sa.Column("updated_at", sa.DateTime(), server_default=sa.text("(CURRENT_TIMESTAMP)"), nullable=True),
        )

    if not _has_table("chat_messages"):
        op.create_table(
            "chat_messages",
            sa.Column("id", sa.Integer(), primary_key=True, index=True),
            sa.Column("session_id", sa.Integer(), sa.ForeignKey("chat_sessions.id"), nullable=False),
            sa.Column("role", sa.Enum("user", "assistant", name="messagerole"), nullable=False),
            sa.Column("content", sa.Text(), nullable=False),
            sa.Column("created_at", sa.DateTime(), server_default=sa.text("(CURRENT_TIMESTAMP)"), nullable=True),
        )

    if not _has_table("evaluation_datasets"):
        op.create_table(
            "evaluation_datasets",
            sa.Column("id", sa.Integer(), primary_key=True, index=True),
            sa.Column("kb_id", sa.Integer(), sa.ForeignKey("knowledge_bases.id", ondelete="CASCADE"), nullable=False),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("name", sa.String(length=200), nullable=False),
            sa.Column("source", sa.String(length=20), nullable=True),
            sa.Column("items", sa.JSON(), nullable=False),
            sa.Column("item_count", sa.Integer(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=True),
        )

    if not _has_table("evaluation_tasks"):
        op.create_table(
            "evaluation_tasks",
            sa.Column("id", sa.Integer(), primary_key=True, index=True),
            sa.Column("kb_id", sa.Integer(), sa.ForeignKey("knowledge_bases.id", ondelete="CASCADE"), nullable=False),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("dataset_id", sa.Integer(), sa.ForeignKey("evaluation_datasets.id", ondelete="CASCADE"), nullable=False),
            sa.Column("status", sa.String(length=20), nullable=True),
            sa.Column("progress", sa.Integer(), nullable=True),
            sa.Column("total_items", sa.Integer(), nullable=True),
            sa.Column("avg_faithfulness", sa.Float(), nullable=True),
            sa.Column("avg_answer_relevancy", sa.Float(), nullable=True),
            sa.Column("avg_context_precision", sa.Float(), nullable=True),
            sa.Column("avg_context_recall", sa.Float(), nullable=True),
            sa.Column("avg_answer_correctness", sa.Float(), nullable=True),
            sa.Column("overall_score", sa.Float(), nullable=True),
            sa.Column("duration_seconds", sa.Float(), nullable=True),
            sa.Column("error_message", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=True),
            sa.Column("completed_at", sa.DateTime(), nullable=True),
        )

    if not _has_table("evaluation_results"):
        op.create_table(
            "evaluation_results",
            sa.Column("id", sa.Integer(), primary_key=True, index=True),
            sa.Column("task_id", sa.Integer(), sa.ForeignKey("evaluation_tasks.id", ondelete="CASCADE"), nullable=False),
            sa.Column("question", sa.Text(), nullable=False),
            sa.Column("answer", sa.Text(), nullable=True),
            sa.Column("contexts", sa.JSON(), nullable=True),
            sa.Column("ground_truth", sa.Text(), nullable=True),
            sa.Column("faithfulness", sa.Float(), nullable=True),
            sa.Column("answer_relevancy", sa.Float(), nullable=True),
            sa.Column("context_precision", sa.Float(), nullable=True),
            sa.Column("context_recall", sa.Float(), nullable=True),
            sa.Column("answer_correctness", sa.Float(), nullable=True),
        )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("evaluation_results")
    op.drop_table("evaluation_tasks")
    op.drop_table("evaluation_datasets")
    op.drop_table("chat_messages")
    op.drop_table("chat_sessions")
