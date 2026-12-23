from alembic import context

from tourniquet.base.schema import metadata

connexion = context.config.attributes["connexion"]
context.configure(
    connection=connexion,
    target_metadata=metadata,
    render_as_batch=connexion.dialect.name == "sqlite",
    transactional_ddl=True,
    compare_type=True,
)
with context.begin_transaction():
    context.run_migrations()
