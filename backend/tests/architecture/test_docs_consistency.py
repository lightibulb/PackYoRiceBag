"""Batch L: written state must track the code, or it is a defect.

P0.2 D14 guarantees a fresh agent can resume from written documents alone.
That guarantee is worthless if the documents silently drift. These checks are
deliberately narrow and mechanical: they assert the few facts that went stale
during the remediation, not prose quality.

No runtime imports; no database.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
VERSIONS = ROOT / "backend" / "alembic" / "versions"
MODULES = ROOT / "backend" / "src" / "pyrb" / "modules"
ADR = ROOT / "docs" / "adr"


def _head_revision() -> str:
    revisions = sorted(p.name.split("_", 1)[0] for p in VERSIONS.glob("0*.py"))
    assert revisions, "no migrations found"
    return revisions[-1]


def test_status_records_the_current_migration_head() -> None:
    status = (ROOT / "docs" / "project" / "STATUS.md").read_text(encoding="utf-8")
    head = _head_revision()
    assert head in status, (
        f"STATUS.md does not mention migration head {head}. "
        "Update it in the same change that adds a migration."
    )


def test_adr_register_lists_every_adr_file() -> None:
    register = (ADR / "README.md").read_text(encoding="utf-8")
    missing = [p.name for p in sorted(ADR.glob("ADR-*.md")) if p.stem.split("-")[1] not in register]
    assert not missing, f"ADR files absent from the register: {missing}"


def test_every_module_has_a_charter() -> None:
    for owner in ("iam", "org", "fiscal", "config", "mdm", "procurement", "inventory"):
        assert (MODULES / owner / "README.md").is_file(), f"{owner} charter missing"


def test_no_module_charter_claims_a_built_module_is_unbuilt() -> None:
    offenders: list[str] = []
    for path in sorted(MODULES.rglob("README.md")):
        if "not yet built" in path.read_text(encoding="utf-8"):
            offenders.append(str(path.relative_to(MODULES)))
    assert not offenders, f"Stale 'not yet built' claim: {offenders}"


def test_handoff_and_status_are_present_and_nonempty() -> None:
    for name in ("STATUS.md", "HANDOFF.md", "OPEN-ISSUES.md"):
        text = (ROOT / "docs" / "project" / name).read_text(encoding="utf-8")
        assert len(text.strip()) > 200, f"{name} is missing or stubbed"


def test_status_declares_verification_honestly() -> None:
    status = (ROOT / "docs" / "project" / "STATUS.md").read_text(encoding="utf-8")
    assert re.search(r"owner-reported|executed nothing|no shell", status), (
        "STATUS.md must distinguish owner-reported CI from agent-executed evidence."
    )


def test_live_guide_describes_the_current_system() -> None:
    """The getting-started guide is LIVE, not history.

    It claimed 'No business logic exists yet' long after four modules shipped.
    A fresh agent reading it would draw the wrong conclusion about the repo.
    """
    guide = (ROOT / "docs" / "guides" / "getting-started.md").read_text(encoding="utf-8")
    assert "No business logic exists yet" not in guide


def test_superseded_decision_records_are_marked() -> None:
    """A superseded decision record must say so at the top."""
    for name in ("P1.5-DECISIONS.md", "P1-FOUNDATION-ASSESSMENT.md"):
        text = (ROOT / "docs" / "project" / name).read_text(encoding="utf-8")
        assert text.startswith(">"), f"{name} is superseded but unmarked"


def test_d12_gate_status_is_consistent_across_documents() -> None:
    status = (ROOT / "docs" / "project" / "STATUS.md").read_text(encoding="utf-8")
    gates = (ROOT / "docs" / "project" / "PHASE3-GATES.md").read_text(encoding="utf-8")
    decisions = (ROOT / "docs" / "project" / "PHASE2-DECISIONS.md").read_text(encoding="utf-8")
    adr = (ROOT / "docs" / "adr" / "ADR-029-branch-authorization-implementation.md").read_text(
        encoding="utf-8"
    )
    if "Status: Proposed" in adr:
        assert "Status: **OPEN**" in gates
        assert "OPEN — hard Phase 3 gate" in decisions
        assert "D12 closed" not in status.lower()
        assert "entry gate passed (D12 closed)" not in status
        assert "branch-level authorization **CLOSED" not in status
