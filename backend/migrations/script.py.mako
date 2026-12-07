"""${message}

Revision ID: ${up_revision}
Revises: ${down_revision | comma,n}
Create Date: ${create_date}
"""

# Bring in the tools used to describe revision IDs and labels.
from typing import Sequence, Union

# Use Alembic’s commands to change the database structure.
from alembic import op
# Use SQLAlchemy to describe tables and columns in the generated migration.
import sqlalchemy as sa
${imports if imports else ""}

# Insert the unique ID of the new migration.
revision: str = ${repr(up_revision)}
# Insert the ID of the migration that must run before this one.
down_revision: Union[str, None] = ${repr(down_revision)}
# Insert any names assigned to this chain of migrations.
branch_labels: Union[str, Sequence[str], None] = ${repr(branch_labels)}
# Insert any additional migrations that need to run first.
depends_on: Union[str, Sequence[str], None] = ${repr(depends_on)}


# Insert the steps that apply this migration.
def upgrade() -> None:
    ${upgrades if upgrades else "pass"}


# Insert the steps that undo this migration.
def downgrade() -> None:
    ${downgrades if downgrades else "pass"}
