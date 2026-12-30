"""Unit tests for operational assurance classification (no database)."""

from __future__ import annotations

import importlib.util
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import ModuleType

import pytest

from pyrb.modules.iam.application.operations_status import classify_operations_state
from pyrb.platform.audit import catalogue
from pyrb.platform.audit.models import AuditEvent
from pyrb.platform.ids import uuid7

SCRIPT = Path(__file__).resolve().parents[4] / "scripts" / "record_ops_heartbeat.py"


def _load_script() -> ModuleType:
    spec = importlib.util.spec_from_file_location("record_ops_heartbeat", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _event(*, outcome: str, occurred_at: datetime) -> AuditEvent:
    return AuditEvent(
        id=uuid7(),
        occurred_at=occurred_at,
        actor_type=catalogue.ACTOR_SERVICE,
        actor_display="ops-heartbeat",
        category=catalogue.CATEGORY_SYSTEM_CONFIG,
        action=catalogue.OPS_BACKUP_COMPLETED,
        outcome=outcome,
        severity=catalogue.SEVERITY_INFO,
        schema_version=1,
    )


def test_classify_operations_state_is_evidence_based() -> None:
    now = datetime(2026, 12, 30, 12, 0, tzinfo=UTC)
    assert classify_operations_state(None, now=now, fresh_for_hours=26) == ("never", None)
    fresh = _event(outcome="success", occurred_at=now - timedelta(hours=2))
    state, age = classify_operations_state(fresh, now=now, fresh_for_hours=26)
    assert state == "fresh" and age == pytest.approx(2.0)
    stale = _event(outcome="success", occurred_at=now - timedelta(hours=30))
    state, _age = classify_operations_state(stale, now=now, fresh_for_hours=26)
    assert state == "stale"
    failed = _event(outcome="failed", occurred_at=now - timedelta(hours=2))
    state, _age = classify_operations_state(failed, now=now, fresh_for_hours=26)
    assert state == "failed"


def test_heartbeat_action_mapping_covers_every_kind_and_outcome() -> None:
    script = _load_script()
    expected = {
        ("retention", "success"): catalogue.OPS_RETENTION_COMPLETED,
        ("retention", "failed"): catalogue.OPS_RETENTION_FAILED,
        ("backup", "success"): catalogue.OPS_BACKUP_COMPLETED,
        ("backup", "failed"): catalogue.OPS_BACKUP_FAILED,
        ("restore_drill", "success"): catalogue.OPS_RESTORE_DRILL_COMPLETED,
        ("restore_drill", "failed"): catalogue.OPS_RESTORE_DRILL_FAILED,
        ("ingress", "success"): catalogue.OPS_INGRESS_VERIFIED,
        ("ingress", "failed"): catalogue.OPS_INGRESS_FAILED,
    }
    for (kind, outcome), action in expected.items():
        assert script.action_for(kind, outcome) == action
        assert action in {value for value in vars(catalogue).values() if isinstance(value, str)}
    with pytest.raises(ValueError):
        script.action_for("unknown", "success")
