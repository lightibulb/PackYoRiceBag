# D7 — Shared Code Policy (Python revision)

Two sanctioned shared homes. Everything else is module-owned.

## packages/pyorice-common — shared value types

**Belongs:**

- `Money(amount: Decimal, currency: str)` — immutable, `@dataclass(frozen=True)`.
  Arithmetic, comparison, formatting. Every monetary field on every entity
  and DTO is `Money`.
- `Qty(amount: Decimal, uom: UoM)` — immutable. Unit-aware quantity.
- `Percent(value: Decimal)` — range-checked on construction.
- `Rate(value: Decimal)` — for unit prices and ratios.
- `Currency` — `StrEnum`.
- `UoM` — `StrEnum` of canonical units (KG, TON, BAG, PIECE).
- `Result[T, E]` — generic success/failure union.
- `DomainError` — base exception with `code`, `message`, `details`.
- `BrandedId[T]` — `NewType` for UUID-based entity IDs.
- `DateOnly`, `DateTime` — ISO-8601 wrapped types.
- `Page[T]`, `Cursor` — pagination primitives.
- `Clock` — `Protocol` for `now()`.

**Never belongs:**

- Any rice-mill calculation.
- Any entity from a module.
- Any SQLAlchemy type.
- Any FastAPI or Pydantic request/response schema.
- Unit conversion factors (those live in master-data as configuration).

**Rules:**

- `packages/pyorice-common` depends only on the standard library
  (`decimal`, `datetime`, `typing`, `uuid`, `enum`).
- Adding a type requires the two-use rule: at least two distinct modules
  need it, and the need is identical.

## apps/api/src/packyoricebag/shared — backend-internal shared kernel

**Belongs:**

- `db/` — `Session` factory, `UnitOfWork` protocol, SQLAlchemy `Base`.
- `kernel/` — `AggregateRoot`, `Entity`, `ValueObject` marker protocols.
- `ids/` — UUID generation and parsing.
- `errors/` — HTTP mapping of `DomainError` to status code and error
  code. Language-agnostic shape.
- `logging/` — `Logger` protocol and `structlog`-based default.
- `outbox/` — `OutboxWriter` protocol and typed event shape.
- `pagination/` — cursor encode/decode.
- `time/` — `SystemClock` implementation of `Clock`.
- `testing/` — factory base classes and Testcontainers helpers used by
  more than one module's tests.

**Never belongs:**

- Any domain entity.
- Any rice-mill rule.
- Any module-specific code used only twice by the same module.

## Promotion rules

1. Two or more modules need the **identical** code with **identical**
   semantics.
2. No rice-mill business rules.
3. Not an entity.

If rule 2 fails (the code encodes a rule), it stays in the module that
owns the rule, and the other module calls it via that module's port.

## What is forbidden in shared code

- `helpers.py`, `utils.py`, `common.py`, `misc.py`.
- Any "helper that might be useful later."
- Any module-specific logic that has no other user yet.
