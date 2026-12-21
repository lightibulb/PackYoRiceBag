"""Live contract allocation computation (single authoritative mechanism).

Allocation is never stored in a mutable counter. It is derived from live
approved/issued purchase-order lines and converted to each contract line's unit
using snapshotted factors. Callers that depend on the result for a decision must
hold the contract allocation advisory lock and lock the contract row first.
"""

from __future__ import annotations

import uuid
from decimal import Decimal, localcontext

from sqlalchemy.orm import Session as SASession

from pyrb.modules.procurement.domain.rules import (
    CALC_PRECISION,
    allowed_contract_quantity,
    convert_snapshot_quantity,
)
from pyrb.modules.procurement.infrastructure.models import ContractLine
from pyrb.modules.procurement.infrastructure.repositories import (
    PurchaseOrderLineRepository,
)


def allocated_by_contract_line(
    session: SASession,
    org_id: uuid.UUID,
    contract_id: uuid.UUID,
    contract_lines: list[ContractLine],
) -> dict[uuid.UUID, Decimal]:
    by_id = {line.id: line for line in contract_lines}
    totals: dict[uuid.UUID, Decimal] = {line.id: Decimal("0") for line in contract_lines}
    consuming = PurchaseOrderLineRepository(session).consuming_for_contract(org_id, contract_id)
    for po_line in consuming:
        if po_line.contract_line_id is None:
            continue
        contract_line = by_id.get(po_line.contract_line_id)
        if contract_line is None:
            continue
        converted = convert_snapshot_quantity(
            Decimal(po_line.ordered_quantity),
            Decimal(po_line.unit_factor_snapshot),
            Decimal(contract_line.unit_factor_snapshot),
        )
        with localcontext() as ctx:
            ctx.prec = CALC_PRECISION
            totals[contract_line.id] = totals[contract_line.id] + converted
    return totals


def remaining_for_contract_line(
    contract_line: ContractLine,
    allocated_quantity: Decimal,
) -> Decimal:
    with localcontext() as ctx:
        ctx.prec = CALC_PRECISION
        allowed = allowed_contract_quantity(
            Decimal(contract_line.contracted_quantity),
            None
            if contract_line.quantity_tolerance_percent is None
            else Decimal(contract_line.quantity_tolerance_percent),
        )
        return allowed - allocated_quantity
