# D6 — Module Dependency Matrix

Rows: a module that wants to depend on another module.
Columns: the module it depends on.

Values:

- **E** = synchronous call via the target's `index.ts` public port
  (allowed).
- **Ev** = allowed only via an internal domain event consumed through
  the outbox (asynchronous).
- **—** = forbidden.
- **blank** = no dependency in v1.

Cells with **—** must be enforced by ESLint `no-restricted-imports`.

|              | iam | org-admin | master-data | procurement | weighbridge-qc | inventory | production | cost-accounting | sales | finance | tax-compliance | reporting | documents | notifications |
|--------------|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| iam          | — | E | E | — | — | — | — | — | — | E | — | — | — | — |
| org-admin    | — | — | — | — | — | — | — | — | — | — | — | — | — | — |
| master-data  | — | E | — | — | — | — | — | — | — | E | E | — | — | — |
| procurement  | E | E | E | — | E | E | — | — | — | E | — | — | Ev | Ev |
| weighbridge-qc| E | E | E | Ev | — | — | — | — | — | — | — | — | Ev | Ev |
| inventory    | E | E | E | — | — | — | — | E | — | E | — | — | Ev | Ev |
| production   | E | E | E | — | — | E | — | E | — | E | — | — | Ev | Ev |
| cost-accounting| E | E | E | Ev | — | Ev | Ev | — | — | E | — | — | — | — |
| sales        | E | E | E | — | — | E | — | — | — | E | — | — | Ev | Ev |
| finance      | E | E | E | — | — | — | — | — | — | — | Ev | — | Ev | Ev |
| tax-compliance| E | E | E | Ev | — | — | — | — | — | E | — | — | — | Ev |
| reporting    | E | E | E | Ev | Ev | Ev | Ev | Ev | Ev | Ev | Ev | — | — | — |
| documents    | E | E | — | — | — | — | — | — | — | — | — | — | — | — |
| notifications| E | E | — | Ev | Ev | Ev | Ev | Ev | Ev | Ev | — | — | — | — |

## Reading the matrix — the key rows

- **iam** may only depend on org-admin (to validate org membership) and
  on master-data (for party identity when users are also parties). It may
  post identity-change journals via finance — this is E, not Ev, because
  audit entries must be atomic with the user change.
- **procurement** may synchronously call `weighbridge-qc` (to fetch QC
  results by ticket id), `inventory` (`InventoryPort.receive`), and
  `finance` (`PostingPort.post`). These are the only synchronous
  cross-context calls in the critical purchase path, and each must be
  inside the receipt's transaction.
- **production** may synchronously call `inventory` (consume inputs,
  emit outputs) and `finance` (post WIP and cost journals).
- **cost-accounting** may consume `production_output.emitted` events
  asynchronously and update valuation. It may also synchronously read
  from inventory and production for valuation. It may post its valuation
  adjustments to finance synchronously.
- **reporting** may read from everything but only via published read
  interfaces or materialised views. It is a read-only consumer.
- **notifications** consumes events from any module but never calls
  another module's write path. Its output is a notification, not a
  business transaction.
- **documents** is a leaf. Everything else attaches documents to it.
  It never calls another module.

## What E means in practice

The depender imports:

~~~
import { InventoryPort } from 'apps/api/src/modules/inventory/index.js';
~~~

and the dependent module's composition root supplies an instance of a
class implementing `InventoryPort`. No module code references the
implementation class.

## What Ev means in practice

The depender registers a handler in `apps/api/src/composition/event-handlers.ts`:

~~~
import { registerHandler } from '../shared/outbox';
import { onProductionOutputEmitted } from '../modules/cost-accounting/index.js';

registerHandler('production_output.emitted', onProductionOutputEmitted);
~~~

The handler executes in the worker (or after-commit hook), not inside
the emitter's transaction. Handlers must be idempotent.

## Prohibited dependencies (regardless of matrix)

- Any module importing from another module's `domain/`, `application/`,
  `infrastructure/`, or `http/` subfolders directly.
- Any module importing another module's Drizzle schema.
- Any cycle among modules. If A calls B and B calls A, one of the calls
  must be moved to an event. This is checked by a static analysis test in
  `apps/api/tests/integration/architecture/module-cycles.test.ts`.

## Composition root

`apps/api/src/composition/` is the only place allowed to import concrete
implementations across module boundaries. It wires:

- Each module's infrastructure repository implementations into the
  corresponding application ports.
- Cross-module application ports (for example providing the `InventoryPort`
  instance to the procurement module).
- HTTP route registrations.
- Event handler registrations.

No module may import from `composition/`. Composition imports from modules.
