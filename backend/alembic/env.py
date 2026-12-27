"""Alembic environment. Composition exception per P0.2 D3.

Single linear history. Every module's models are imported below so autogenerate
can see them; triggers, functions and grants are NOT visible to autogenerate and
are hand-reviewed (P0.3 D12). alembic_version lives in public by default.
"""

from __future__ import annotations

from logging.config import fileConfig

from alembic import context
from sqlalchemy import Connection, create_engine, pool

from pyrb.config import get_settings
from pyrb.modules.config.infrastructure import models as config_models  # noqa: F401
from pyrb.modules.fiscal.infrastructure import models as fiscal_models  # noqa: F401
from pyrb.modules.iam.infrastructure import models as iam_models  # noqa: F401
from pyrb.modules.inventory.infrastructure import models as inventory_models  # noqa: F401
from pyrb.modules.mdm.infrastructure import import_models as mdm_import_models  # noqa: F401
from pyrb.modules.mdm.infrastructure import models as mdm_models  # noqa: F401
from pyrb.modules.mdm.infrastructure import product_models as mdm_product_models  # noqa: F401
from pyrb.modules.mdm.infrastructure import uom_models as mdm_uom_models  # noqa: F401
from pyrb.modules.org.infrastructure import location_models as org_loc_models  # noqa: F401
from pyrb.modules.org.infrastructure import models as org_models  # noqa: F401
from pyrb.modules.procurement.infrastructure import (  # noqa: F401
    models as procurement_models,
)
from pyrb.modules.procurement.infrastructure import (  # noqa: F401
    quality_models as procurement_quality_models,
)
from pyrb.modules.procurement.infrastructure import (  # noqa: F401
    receipt_models as procurement_receipt_models,
)
from pyrb.modules.procurement.infrastructure import (  # noqa: F401
    reconciliation_models as procurement_reconciliation_models,
)
from pyrb.modules.procurement.infrastructure import (  # noqa: F401
    weighbridge_models as procurement_weighbridge_models,
)
from pyrb.platform.audit import models as audit_models  # noqa: F401
from pyrb.platform.db import Base

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def _database_url() -> str:
    return get_settings().database.url


def run_migrations_offline() -> None:
    context.configure(
        url=_database_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        include_schemas=True,
        compare_type=True,
        compare_server_default=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def _do_run_migrations(connection: Connection) -> None:
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        include_schemas=True,
        compare_type=True,
        compare_server_default=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    engine = create_engine(_database_url(), poolclass=pool.NullPool)
    try:
        with engine.connect() as connection:
            _do_run_migrations(connection)
    finally:
        engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
