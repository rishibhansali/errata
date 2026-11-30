from alembic import context
from sqlalchemy import create_engine
from errata.settings import Settings

url = Settings().database_url
if url is None:
    raise RuntimeError('ERRATA_DATABASE_URL is required')
engine = create_engine(url.get_secret_value().replace('postgresql://', 'postgresql+psycopg://', 1))
with engine.connect() as connection:
    context.configure(connection=connection)
    with context.begin_transaction():
        context.run_migrations()
