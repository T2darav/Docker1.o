"""Deploy-time migrations: `python -m app.migrate` (the migrate task in compose and ECS).

Rolling back means deploying an older image against a database that a newer release
already migrated. With expand/contract migrations the old code works on that schema, but
`alembic upgrade head` would fail on the revision it doesn't know and block the rollback.
So when the database is ahead of this release, log it and do nothing.
"""

import logging

from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, pool

from app.config import get_settings
from app.logging import configure_logging

log = logging.getLogger("app.migrate")


def main(config_path: str = "alembic.ini") -> None:
    config = Config(config_path)
    engine = create_engine(get_settings().database_url, poolclass=pool.NullPool)
    with engine.connect() as connection:
        current = MigrationContext.configure(connection).get_current_revision()
    known = {rev.revision for rev in ScriptDirectory.from_config(config).walk_revisions()}
    if current is not None and current not in known:
        log.warning(
            "database is ahead of this release; skipping migrations (rollback)",
            extra={"fields": {"database_revision": current}},
        )
        return
    command.upgrade(config, "head")


if __name__ == "__main__":
    configure_logging(get_settings().log_level)
    main()
