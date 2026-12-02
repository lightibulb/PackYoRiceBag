# D8 — Naming and Coding Standards (Python revision)

## Naming

### Files and packages

| Kind | Convention | Example |
|---|---|---|
| Python package (module dir) | snake_case | `cost_accounting`, `weighbridge_qc` |
| Domain entity file | snake_case, singular | `inventory_lot.py` |
| Value object file | snake_case, singular | `lot_dimension.py` |
| Domain service file | snake_case, verb_noun | `availability_calculator.py` |
| Command file | snake_case, verb_noun | `receive_stock.py` |
| Query file | snake_case, noun_query | `stock_balance_query.py` |
| Repository impl | `sqlalchemy_<noun>_repository.py` | `sqlalchemy_inventory_repository.py` |
| SQLAlchemy model | `<prefix>_<table>.py` | `inv_stock_movement.py` |
| FastAPI route file | `<resource>.py` | `stock_balances.py` |
| Pydantic schema file | `<resource>_http.py` | `purchase_receipt_http.py` |
| Test file | `test_<subject>.py` | `test_reserve_stock.py` |
| Migration | `YYYYMMDD_HHMM_<slug>.py` (Alembic) | `20250130_1200_add_stock_reservation.py` |
| React component file | PascalCase, `.tsx` | `DataTable.tsx` |
| TS hook file | `use-<verb>.ts` | `use-stock-balance.ts` |

### Python code identifiers

| Kind | Convention | Example |
|---|---|---|
| `Protocol` / `ABC` | PascalCase | `InventoryPort` |
| Type alias | PascalCase | `PurchaseReceiptState` |
| `dataclass` / class | PascalCase | `InventoryLot` |
| `Enum` | PascalCase, members UPPER_SNAKE | `MovementType.RECEIPT_IN` |
| Function | snake_case | `receive_stock()`, `calculate_mass_balance()` |
| Variable | snake_case | `available_qty` |
| Boolean | snake_case, `is_`/`has_`/`can_` prefix | `is_posted`, `has_reservation` |
| Module-level constant | UPPER_SNAKE_CASE | `MAX_TAX_RATE` |
| Private helper | `_` prefix | `_compute_allocations()` |
| Pydantic schema | PascalCase with suffix | `PurchaseReceiptCreate`, `PurchaseReceiptResponse` |
| Domain event | PascalCase with `Event` suffix | `PurchaseReceiptSubmitted` |

### Database

Unchanged from P0.2 v1 — prefixed snake_case tables, snake_case
columns. `numeric` for money and quantity. Column names ending in
`_amount` carry a currency companion where multi-currency is possible;
`_qty` and `_uom` pair as before.

Module prefixes: `iam_`, `org_`, `md_`, `proc_`, `wbqc_`, `inv_`,
`prod_`, `cost_`, `sales_`, `fin_`, `tax_`, `rep_`, `doc_`, `wf_`.
Cross-cutting tables use no prefix: `outbox`, `audit_log`,
`idempotency_key`.

### API routes

Unchanged from P0.2 v1 — kebab-case plural resource paths, `/api/v1/`
prefix, `Idempotency-Key` and `X-CSRF-Token` headers.

## Coding standards

### Type safety

- `mypy --strict` across all packages. Not negotiable.
- `from typing import Any` is forbidden in module code. If a value is
  genuinely unknown, use `object` and narrow with `isinstance`.
- Public functions have explicit return type annotations.
- `# type: ignore[...]` requires a specific error code in the brackets
  and a comment. Bare `# type: ignore` is forbidden.

### Null handling

- Use `None` for absent values. Do not mix `None` and a sentinel.
- Prefer discriminated unions (Pydantic or `Literal` types) over
  `T | None` when "why is it None" matters.

### Input validation

- FastAPI routes declare Pydantic models for request bodies, query
  parameters, and path parameters. Every input is validated.
- Pydantic models are the source of the OpenAPI schema and thus the
  frontend's types.
- Every external boundary (env var, file read, external API response)
  is validated with Pydantic or explicit `assert` on parse.
- Domain invariants are enforced by `__post_init__` on frozen
  dataclasses or by explicit `assert` helpers. They are not re-checked
  in HTTP routes.

### Exception handling

- Domain errors inherit from `DomainError` (see D10).
- `try / except` is used only where recovery is meaningful.
- Bare `except:` is forbidden.
- `except Exception:` is forbidden unless re-raising after logging
  with a specific reason. Use `except SpecificError:` always.
- Swallowing exceptions (`pass` in `except`) is forbidden.

### Function size

- Target 40 lines. Longer is acceptable when splitting is artificial.
- Files may be long when cohesive.
- Modules: if `__init__.py` grows past ~80 lines, something is wrong.
  Split the public surface docstring or reduce exports.

### Dependency injection

- No globals. Every dependency is threaded from `composition/container.py`.
- Commands and queries accept a `deps` parameter (a `TypedDict` or a
  small `@dataclass`) that carries their ports. Or they accept their
  ports as explicit `Protocol`-typed parameters.
- No DI framework. Manual wiring at the composition root.

### Immutability

- Value objects are `@dataclass(frozen=True, slots=True)`.
- Entities expose intention-revealing methods (`lot.move_to(warehouse)`)
  not setters.
- Function arguments are not mutated. Return new values.
- Collections returned from repositories are `tuple[...]` or `Sequence`,
  not mutable lists, unless the caller needs to mutate.

### Side effects

- Pure functions preferred.
- Anything that writes to the DB, sends email, or writes a file is an
  infrastructure adapter or an application command.
- Domain-layer functions never log. Logging happens at application or
  HTTP layer.

### Documentation

- Every public module (`packages/pyorice_common/*`) has a module
  docstring explaining its purpose in one sentence.
- Every public class and function in a shared package has a docstring.
- Application commands have a docstring describing the use case.
- Ports (`Protocol`) have a docstring describing their contract.
- Internal helpers do not require docstrings; a one-line comment for
  a non-obvious invariant is enough.

### Logging

See D10. Rules:

- `print()` is forbidden in `apps/api/src` and `packages/*/src`.
- `logging.getLogger(__name__)` is used only inside `shared/logging/`.
  Elsewhere, inject `Logger` from the composition.
- Structured fields (see D10), short human-readable messages.

### Async policy

- Route handlers MUST be `def`, not `async def`. Enforced by a ruff
  rule (`ASYNC-ROUTE` custom rule or a `grep` in CI).
- Worker code MAY be `async def`. It lives only under
  `apps/api/src/packyoricebag/worker.py` and
  `apps/api/src/packyoricebag/infra/procrastinate_app.py` and their
  helpers.
- Third-party async libraries are used only in the worker.

### Security

- All SQL through SQLAlchemy parameterised queries. `text()` with
  f-strings is forbidden.
- `eval`, `exec`, and `importlib.import_module` on user input are
  forbidden.
- `dangerouslySetInnerHTML` on user content is forbidden on the
  frontend.
- User-provided URLs validated against an allowlist before fetch.
