# D4 — Backend Module Structure (Python)

Every bounded context lives under
`apps/api/src/packyoricebag/modules/<ctx>/`.

## Canonical module layout

~~~text
modules/<ctx>/
├── domain/
│   ├── entities/                 # aggregate roots and their inner entities
│   ├── value_objects/            # immutable value objects
│   ├── services/                 # pure domain services
│   ├── events/                   # typed domain events (Pydantic models or dataclasses)
│   ├── policies/                 # configuration-backed rule objects
│   └── errors/                   # module-specific DomainError subclasses
├── application/
│   ├── commands/                 # one file per use case, verb_noun.py
│   ├── queries/                  # read-side use cases, noun_query.py
│   ├── ports/                    # Protocol interfaces
│   └── services/                 # orchestrators that are neither command nor query
├── infrastructure/
│   ├── repositories/             # SQLAlchemy-backed implementations of ports
│   ├── models/                   # SQLAlchemy ORM models (Mapped[])
│   ├── mappers/                  # ORM row <-> domain object
│   └── adapters/                 # external IO
├── http/                         # ONLY for modules reachable via API
│   ├── routes/                   # FastAPI routers
│   ├── schemas/                  # Pydantic request/response models
│   └── mappers/                  # domain DTO -> HTTP schema
├── tests/                        # unit tests for this module
└── __init__.py                   # THE module's public surface (via __all__)
~~~

## `__init__.py` — the only legitimate cross-module entry

Each module's `__init__.py` re-exports **only**:

- Application ports (`InventoryPort`, `PostingPort`, ...).
- Public DTOs used in port contracts.
- Public domain event types (as types, for consumers to inspect).
- Module registration factory (`register_<module>_module(container)`).

`__init__.py` **must not** re-export:

- Repositories.
- SQLAlchemy models.
- Internal domain entities.
- Infrastructure adapters.
- FastAPI routers (those are resolved via `composition/routes.py`).

Because Python's imports are lax, enforcement is via **import-linter**
contracts (see D6 and D12), mypy, and code review — not via the
language.

## Which layers each module needs

Authoritative: a module's directory may not contain layers not listed
here without an ADR amendment.

| Module | domain | application | infrastructure | http |
|---|---|---|---|---|
| iam | yes | yes | yes | yes |
| org_admin | yes | yes | yes | yes |
| master_data | yes | yes | yes | yes |
| procurement | yes | yes | yes | yes |
| weighbridge_qc | yes | yes | yes | yes |
| inventory | yes | yes | yes | yes |
| production | yes | yes | yes | yes |
| cost_accounting | yes | yes | yes | limited (read-only) |
| sales | yes | yes | yes | yes |
| finance | yes | yes | yes | yes |
| tax_compliance | yes | yes | yes | limited |
| reporting | no domain | yes (queries only) | yes (views) | yes (read-only) |
| documents | minimal domain | yes | yes | yes |
| notifications | yes (workflow state) | yes | yes | yes |

## Placement rules

- **Entities** go in `domain/entities/`. One aggregate root per file,
  with inner entities in the same file.
- **Value objects** go in `domain/value_objects/`. Each is an immutable
  `@dataclass(frozen=True, slots=True)` or a small class with `__slots__`.
- **Domain services** are `@staticmethod` functions or small classes with
  no IO. Only created when a rule spans more than one entity.
- **Commands and queries** are one file each. A command file exports a
  `<VerbNoun>Command` (Pydantic model) and a
  `handle_<verb>_<noun>(cmd, deps) -> Result` function.
- **Ports** are `typing.Protocol` definitions in `application/ports/`.
  A port never imports FastAPI, SQLAlchemy, or any framework type.
- **Repository implementations** live in `infrastructure/repositories/`
  and implement the port. They may import SQLAlchemy.
- **SQLAlchemy models** live in `infrastructure/models/`. Each module
  owns its models. `apps/api/src/packyoricebag/infra/db/base.py` imports
  every module's model package so that Alembic autogenerate sees them.
  Nothing else imports another module's models.
- **FastAPI routers** are registered via `http/routes/<resource>.py`
  exporting an `APIRouter`. The composition root includes them.
- **Pydantic schemas for HTTP** live in `http/schemas/`. They generate
  the OpenAPI spec that the frontend consumes.
- **Domain events** are `@dataclass(frozen=True)` classes in
  `domain/events/`. Emitting is done by writing to the outbox in the
  application command handler, in the same transaction as the state
  change.

## Illustrative example: inventory module

~~~text
modules/inventory/
├── domain/
│   ├── entities/
│   │   ├── inventory_lot.py
│   │   ├── stock_reservation.py
│   │   └── warehouse_transfer.py
│   ├── value_objects/
│   │   ├── lot_dimension.py
│   │   ├── movement_type.py
│   │   └── ownership.py
│   ├── services/
│   │   └── availability_calculator.py
│   ├── events/
│   │   ├── stock_moved.py
│   │   └── stock_reserved.py
│   └── errors/
│       └── insufficient_available_stock.py
├── application/
│   ├── commands/
│   │   ├── receive_stock.py
│   │   ├── issue_stock.py
│   │   ├── reserve_stock.py
│   │   └── transfer_stock.py
│   ├── queries/
│   │   ├── stock_balance_query.py
│   │   └── lot_history_query.py
│   └── ports/
│       ├── inventory_port.py
│       └── inventory_repository.py
├── infrastructure/
│   ├── repositories/
│   │   └── sqlalchemy_inventory_repository.py
│   ├── models/
│   │   ├── inv_lot.py
│   │   ├── inv_stock_movement.py
│   │   ├── inv_stock_balance.py
│   │   └── inv_stock_reservation.py
│   └── mappers/
│       └── inventory_mappers.py
├── http/
│   ├── routes/
│   │   ├── stock_balances.py
│   │   └── reservations.py
│   └── schemas/
│       └── inventory_http.py
├── tests/
│   ├── test_availability_calculator.py
│   └── test_reserve_stock.py
└── __init__.py
~~~

## Prohibited structures

- A `BaseRepository[T]` abstract class shared across modules. Forbidden.
- A generic `BaseModel` with CRUD methods. Forbidden.
- A command bus, query bus, or mediator. Forbidden.
- Wrapping every SQLAlchemy call in a DAO "so it can be swapped."
  Forbidden.
- `utils.py` per module. Forbidden.
- `async def` route handlers. Forbidden in `http/` unless an explicit
  comment explains why sync blocking is safe (it never is if SQLAlchemy
  is sync).

## Session and transaction boundary

- Each HTTP request gets one SQLAlchemy `Session` via FastAPI's
  dependency injection (`Depends(get_session)`).
- The session begins a transaction implicitly and commits at the end
  of a successful request (via a dependency teardown).
- **Commands that need atomic multi-step work use `with session.begin():`
  explicitly.** Nested transaction usage is documented per command.
- The `UnitOfWork` port wraps `Session` for cases where a command wants
  to be testable without SQLAlchemy. It is a thin protocol, not a
  framework.
