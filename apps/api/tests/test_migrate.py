import logging

import pytest
from sqlalchemy import create_engine, text

from app.config import get_settings
from app.migrate import main


def set_revision(revision: str) -> str:
    engine = create_engine(get_settings().database_url)
    with engine.begin() as conn:
        previous = conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
        conn.execute(text("UPDATE alembic_version SET version_num = :r"), {"r": revision})
    engine.dispose()
    return str(previous)


def test_upgrade_is_a_no_op_at_head() -> None:
    main()  # conftest already migrated the test database to head


def test_rollback_to_older_image_skips_migrations(caplog: pytest.LogCaptureFixture) -> None:
    head = set_revision("9999_from_a_newer_release")
    try:
        with caplog.at_level(logging.WARNING, logger="app.migrate"):
            main()
        assert "database is ahead of this release" in caplog.text
    finally:
        set_revision(head)
