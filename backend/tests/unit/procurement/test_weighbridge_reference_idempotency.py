"""P3.2 pure reference and idempotency helpers. No database, no HTTP."""

from __future__ import annotations

import uuid

import pytest

from pyrb.modules.procurement.application.commands.common import (
    normalize_idempotency_key,
    request_hash,
)
from pyrb.modules.procurement.domain.errors import (
    ProcurementInvalidError,
    ProcurementReferenceInvalidError,
)
from pyrb.modules.procurement.domain.weighbridge_rules import (
    assert_contract_po_consistency,
    assert_product_reference,
    resolve_supplier_reference,
)

A = uuid.uuid4()
B = uuid.uuid4()
C = uuid.uuid4()
PO = uuid.uuid4()
PRODUCT = uuid.uuid4()
VARIANT = uuid.uuid4()


def test_supplier_reference_must_agree_and_derives_when_omitted() -> None:
    assert resolve_supplier_reference(None, C, C) == C
    assert resolve_supplier_reference(C, C, None) == C
    assert resolve_supplier_reference(None, None, None) is None
    with pytest.raises(ProcurementReferenceInvalidError):
        resolve_supplier_reference(A, B, None)
    with pytest.raises(ProcurementReferenceInvalidError):
        resolve_supplier_reference(A, None, B)


def test_contract_and_purchase_order_must_agree() -> None:
    assert_contract_po_consistency(None, PO)
    assert_contract_po_consistency(PO, None)
    assert_contract_po_consistency(PO, PO)
    with pytest.raises(ProcurementReferenceInvalidError):
        assert_contract_po_consistency(A, B)


def test_product_reference_must_agree_with_line() -> None:
    assert_product_reference(None, None, PRODUCT, VARIANT)
    assert_product_reference(PRODUCT, VARIANT, PRODUCT, VARIANT)
    assert_product_reference(PRODUCT, None, PRODUCT, None)
    with pytest.raises(ProcurementReferenceInvalidError):
        assert_product_reference(A, None, B, None)
    with pytest.raises(ProcurementReferenceInvalidError):
        assert_product_reference(PRODUCT, A, PRODUCT, B)
    # An omitted expected reference places no constraint.
    assert_product_reference(PRODUCT, VARIANT, PRODUCT, None)
    assert_product_reference(None, VARIANT, PRODUCT, VARIANT)


def test_idempotency_key_validation() -> None:
    assert normalize_idempotency_key(None) is None
    assert normalize_idempotency_key("  abc-123  ") == "abc-123"
    with pytest.raises(ProcurementInvalidError):
        normalize_idempotency_key("")
    with pytest.raises(ProcurementInvalidError):
        normalize_idempotency_key("x" * 129)


def test_request_hash_is_deterministic_and_payload_sensitive() -> None:
    payload = {"ticket_id": str(A), "weight_value": "18000"}
    assert request_hash(payload) == request_hash(dict(payload))
    assert request_hash(payload) != request_hash({**payload, "weight_value": "18001"})
    assert len(request_hash(payload)) == 64
