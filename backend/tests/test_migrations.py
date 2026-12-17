import sqlite3

from alembic import command
from alembic.config import Config as AlembicConfig

from app.db import Base


def test_migration_initiale_cree_les_tables_du_modele(tmp_path):  # BCK-02
    db = tmp_path / "m.db"
    cfg = AlembicConfig("alembic.ini")
    cfg.set_main_option("sqlalchemy.url", f"sqlite:///{db}")
    command.upgrade(cfg, "head")
    tables = {r[0] for r in sqlite3.connect(db).execute("select name from sqlite_master where type='table'")}
    assert {"sessions", "recognitions", "alternatives", "settings"} <= tables
    assert set(Base.metadata.tables) <= tables


def test_migration_et_modele_ont_les_memes_colonnes(tmp_path):  # BCK-02 : pas de dérive entre les deux
    from sqlalchemy import create_engine, inspect

    db = tmp_path / "m.db"
    cfg = AlembicConfig("alembic.ini")
    cfg.set_main_option("sqlalchemy.url", f"sqlite:///{db}")
    command.upgrade(cfg, "head")
    eng = create_engine(f"sqlite:///{db}")
    insp = inspect(eng)
    for name, table in Base.metadata.tables.items():
        assert {c["name"] for c in insp.get_columns(name)} == {c.name for c in table.columns}, name
    eng.dispose()
