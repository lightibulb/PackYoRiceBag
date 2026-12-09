# ADR-026: Two-Tier Module Facades and Owner-Only Cross-Module Writes

Status: Accepted (owner remediation directive, 2026-12-09)
Date: 2026-12-09
Refines: ADR-005, P0.2 D3/D4/D6. Ratifies the module placement declared by
ADR-022 decision 12 and ADR-023 decision 10.

## Context

Batch I inspection found three concrete defects:

1. Every module `__init__.py` was empty or a docstring. No public interface existed,
   so foreign modules imported `iam.api.dependencies`, `iam.application.authorization`
   and `iam.domain.*` directly.
2. `org/application/commands/organizations.py` inserted `iam.user`, `iam.membership`
   and `iam.grant` rows. `iam/bootstrap.py` inserted `org.organization` rows. Both
   violated owner-only schema writes.
3. `.importlinter` enforced only platform-not-importing-modules.

## Decision

1. **Two documented facades per module.**
   - `pyrb.modules.<m>` exports application and domain contracts: contexts,
     services, DTOs, errors, permission namespace. It does NOT import FastAPI.
   - `pyrb.modules.<m>.api` exports HTTP wiring (routers, IAM dependency factories).
   Foreign modules may name ONLY these two paths. Deeper imports are a CI failure.
2. **Owner-only writes across modules.** A cross-module write goes through the
   owning module's application service inside the caller's transaction. Services
   never commit; the initiating command handler owns the transaction.
   - `iam.application.provisioning.provision_initial_admin` writes iam rows.
   - `org.application.provisioning.create_organization` writes org rows.
3. **`fiscal` and `config` are ratified** as first-class modules outside the original
   fourteen-module tree. Rationale unchanged from ADR-022/023: fiscal control is
   consumed by many modules, and business configuration cannot live in platform
   because platform may not import iam authorization.
4. **Enforcement is layered.** import-linter forbids platform-to-module imports and
   enforces domain purity. An AST architecture test enforces facade-only DIRECT
   imports, because import-linter forbidden contracts follow transitive chains and
   would flag a facade's own legitimate re-exports.

## Consequences

- The IAM facade must not export `bootstrap`: bootstrap imports the org facade, so
  exporting it would create a cycle.
- Application and domain code no longer imports FastAPI transitively through the
  contract facade.
- Tests remain exempt from the facade rule; white-box tests may reach internals.

## Verification

`backend/tests/architecture/test_module_boundaries.py` proves facade-only imports,
no foreign infrastructure access, api-not-importing-infrastructure, facade presence,
and a single shared `org_admin` role name.
