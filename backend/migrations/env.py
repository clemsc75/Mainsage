import os

from alembic import context
from sqlalchemy import create_engine

from app.db import Base

config = context.config
url = config.get_main_option("sqlalchemy.url") or os.environ.get("MAINSAGE_DB_URL", "sqlite:///data/mainsage.db")

if context.is_offline_mode():
    context.configure(url=url, target_metadata=Base.metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    engine = create_engine(url)
    try:
        with engine.connect() as connection:
            context.configure(connection=connection, target_metadata=Base.metadata)
            with context.begin_transaction():
                context.run_migrations()
    finally:
        engine.dispose()
