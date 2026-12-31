"""Static frontend/backend contract check for the Operations assurance page."""

from __future__ import annotations

import ast
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OPERATIONS_TS = ROOT / "frontend" / "src" / "pages" / "Operations.tsx"
NAV_TS = ROOT / "frontend" / "src" / "lib" / "nav.ts"
API_TS = ROOT / "frontend" / "src" / "lib" / "api.ts"
ROUTES_PY = ROOT / "backend" / "src" / "pyrb" / "modules" / "iam" / "api" / "operations_routes.py"


def _interface_body(source: str, name: str) -> str:
    match = re.search(rf"interface {re.escape(name)} \{{(?P<body>.*?)\n\}}", source, re.S)
    assert match is not None, f"frontend interface {name} missing"
    return match.group("body")


def _top_level_fields(body: str) -> set[str]:
    return set(re.findall(r"^  ([a-z_][a-z0-9_]*):", body, re.M))


def _nested_fields(body: str, field: str) -> set[str]:
    match = re.search(rf"^  {re.escape(field)}: \{{(?P<nested>.*?)^  \}};", body, re.M | re.S)
    assert match is not None, f"frontend nested field {field} missing"
    return set(re.findall(r"^\s+([a-z_][a-z0-9_]*):", match.group("nested"), re.M))


def _backend_model_fields(name: str) -> set[str]:
    tree = ast.parse(ROUTES_PY.read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and node.name == name:
            return {
                stmt.target.id
                for stmt in node.body
                if isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name)
            }
    raise AssertionError(f"backend response model {name} missing")


def test_frontend_operations_interfaces_match_backend_response_models() -> None:
    source = OPERATIONS_TS.read_text(encoding="utf-8")
    status_body = _interface_body(source, "OperationsStatus")
    check_body = _interface_body(source, "OperationsCheck")
    assert _top_level_fields(status_body) == _backend_model_fields("OperationsStatusResponse")
    assert _top_level_fields(check_body) == _backend_model_fields("OperationsCheckResponse")
    assert _nested_fields(status_body, "branch_authorization") == _backend_model_fields(
        "BranchPostureResponse"
    )
    assert 'api.get<OperationsStatus>("/operations/status")' in source


def test_frontend_operations_uses_api_v1_prefix_and_same_permission() -> None:
    api_source = API_TS.read_text(encoding="utf-8")
    assert 'const API_BASE = "/api/v1";' in api_source
    nav_source = NAV_TS.read_text(encoding="utf-8")
    operations_nav = re.search(r"\{\s*to: \"/operations\",.*?\n      \}", nav_source, re.S)
    assert operations_nav is not None, "Operations navigation entry missing"
    assert 'perm: "audit:events.read"' in operations_nav.group(0)


def test_operations_route_declares_permission_and_path() -> None:
    source = ROUTES_PY.read_text(encoding="utf-8")
    assert 'router = APIRouter(prefix="/api/v1/operations"' in source
    assert '@router.get("/status", response_model=OperationsStatusResponse)' in source
    assert "Depends(require_permission(AUDIT_EVENTS_READ))" in source
    tree = ast.parse(source)
    imported = {
        alias.name
        for node in tree.body
        if isinstance(node, ast.ImportFrom) and node.module == "pyrb.platform.audit.permissions"
        for alias in node.names
    }
    assert "AUDIT_EVENTS_READ" in imported


def test_retention_heartbeat_route_is_limited_to_retention_permission() -> None:
    source = ROUTES_PY.read_text(encoding="utf-8")
    assert (
        '@router.post("/heartbeat", response_model=RetentionHeartbeatResponse, status_code=201)'
        in source
    )
    assert 'RETENTION_HEARTBEAT_PERMISSION: Final = "mdm:imports.retention.manage"' in source
    assert "Depends(require_permission(RETENTION_HEARTBEAT_PERMISSION))" in source
    assert 'kind: Literal["retention"]' in source
    assert "record_heartbeat(" in source
