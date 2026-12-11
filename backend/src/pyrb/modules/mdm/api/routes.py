"""mdm HTTP edge. Thin: parse, delegate, return typed views. No route commits,
no route imports infrastructure (P0.2 D6). Domain errors subclass AppError
and reach the central RFC 9457 handler untouched (Batch K contract). org_id
is client-supplied but NEVER trusted: require_permission verifies membership
and grants server-side; a foreign organization yields no authority."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session as SASession

from pyrb.modules.iam import AuthorizationContext
from pyrb.modules.iam.api import require_permission
from pyrb.modules.mdm.api import schemas
from pyrb.modules.mdm.application import permissions as perms
from pyrb.modules.mdm.application import queries
from pyrb.modules.mdm.application.commands import addresses, contacts, parties, roles
from pyrb.modules.mdm.application.dto import DuplicateWarning, PartyView
from pyrb.modules.mdm.application.errors import PartyNotFoundError
from pyrb.platform.db import session_dependency

router = APIRouter(prefix="/api/v1/mdm", tags=["mdm"])

SessionDep = Annotated[SASession, Depends(session_dependency)]
Limit = Annotated[int, Query(ge=1, le=200)]
Offset = Annotated[int, Query(ge=0)]


def _party_response(view: PartyView) -> schemas.PartyResponse:
    return schemas.PartyResponse(**view.__dict__)


def _warning_responses(
    warnings: list[DuplicateWarning],
) -> list[schemas.DuplicateWarningResponse]:
    return [schemas.DuplicateWarningResponse(**w.__dict__) for w in warnings]


@router.post("/parties", response_model=schemas.PartyCreateResponse, status_code=201)
def create_party(
    body: schemas.PartyCreateRequest,
    session: SessionDep,
    context: Annotated[AuthorizationContext, Depends(require_permission(perms.PARTIES_CREATE))],
) -> schemas.PartyCreateResponse:
    party, warnings = parties.handle_create_party(
        session,
        context,
        party_type=body.party_type,
        display_name=body.display_name,
        legal_name=body.legal_name,
        trading_name=body.trading_name,
        registration_number=body.registration_number,
        external_ref=body.external_ref,
    )
    return schemas.PartyCreateResponse(
        party=_party_response(queries.party_view(party)),
        duplicate_warnings=_warning_responses(warnings),
    )


@router.get("/parties", response_model=list[schemas.PartyResponse])
def list_parties(
    session: SessionDep,
    context: Annotated[AuthorizationContext, Depends(require_permission(perms.PARTIES_READ))],
    q: Annotated[str | None, Query(min_length=1, max_length=255)] = None,
    party_type: schemas.PartyType | None = None,
    status: schemas.StatusFilter | None = None,
    role_code: Annotated[str | None, Query(min_length=1, max_length=32)] = None,
    sort_by: schemas.SortField = "display_name",
    order: schemas.SortOrder = "asc",
    limit: Limit = 50,
    offset: Offset = 0,
) -> list[schemas.PartyResponse]:
    views = queries.list_parties(
        session,
        context.org_id,
        q=q,
        party_type=party_type,
        status=status,
        role_code=role_code,
        sort_by=sort_by,
        descending=order == "desc",
        limit=limit,
        offset=offset,
    )
    return [_party_response(v) for v in views]


@router.get("/parties/{party_id}", response_model=schemas.PartyDetailResponse)
def get_party_detail(
    party_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[AuthorizationContext, Depends(require_permission(perms.PARTIES_READ))],
) -> schemas.PartyDetailResponse:
    view = queries.get_party(session, party_id, context.org_id)
    if view is None:
        raise PartyNotFoundError()
    role_views = queries.list_party_roles(session, context.org_id, party_id)
    return schemas.PartyDetailResponse(
        party=_party_response(view),
        roles=[schemas.PartyRoleResponse(**r.__dict__) for r in role_views],
    )


@router.patch("/parties/{party_id}", response_model=schemas.PartyResponse)
def update_party(
    party_id: uuid.UUID,
    body: schemas.PartyUpdateRequest,
    session: SessionDep,
    context: Annotated[AuthorizationContext, Depends(require_permission(perms.PARTIES_UPDATE))],
) -> schemas.PartyResponse:
    changes = {name: getattr(body, name) for name in body.model_fields_set}
    party = parties.handle_update_party(session, context, party_id=party_id, changes=changes)
    return _party_response(queries.party_view(party))


@router.post("/parties/{party_id}/deactivate", response_model=schemas.PartyResponse)
def deactivate_party(
    party_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[AuthorizationContext, Depends(require_permission(perms.PARTIES_DEACTIVATE))],
) -> schemas.PartyResponse:
    party = parties.handle_set_party_active(session, context, party_id=party_id, active=False)
    return _party_response(queries.party_view(party))


@router.post("/parties/{party_id}/activate", response_model=schemas.PartyResponse)
def activate_party(
    party_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[AuthorizationContext, Depends(require_permission(perms.PARTIES_UPDATE))],
) -> schemas.PartyResponse:
    party = parties.handle_set_party_active(session, context, party_id=party_id, active=True)
    return _party_response(queries.party_view(party))


@router.post("/parties/{party_id}/roles", response_model=schemas.PartyRoleResponse)
def assign_party_role(
    party_id: uuid.UUID,
    body: schemas.RoleAssignRequest,
    session: SessionDep,
    context: Annotated[AuthorizationContext, Depends(require_permission(perms.PARTY_ROLES_ASSIGN))],
) -> schemas.PartyRoleResponse:
    assignment = roles.handle_assign_role(
        session, context, party_id=party_id, role_code=body.role_code
    )
    return schemas.PartyRoleResponse(**queries.role_view(assignment).__dict__)


@router.post(
    "/parties/{party_id}/roles/{assignment_id}/deactivate",
    response_model=schemas.PartyRoleResponse,
)
def deactivate_party_role(
    party_id: uuid.UUID,
    assignment_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[AuthorizationContext, Depends(require_permission(perms.PARTY_ROLES_REVOKE))],
) -> schemas.PartyRoleResponse:
    assignment = roles.handle_deactivate_role(
        session, context, party_id=party_id, assignment_id=assignment_id
    )
    return schemas.PartyRoleResponse(**queries.role_view(assignment).__dict__)


@router.get("/parties/{party_id}/contacts", response_model=list[schemas.PartyContactResponse])
def list_party_contacts(
    party_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[AuthorizationContext, Depends(require_permission(perms.PARTIES_READ))],
    limit: Limit = 50,
    offset: Offset = 0,
) -> list[schemas.PartyContactResponse]:
    views = queries.list_contacts(session, context.org_id, party_id, limit=limit, offset=offset)
    return [schemas.PartyContactResponse(**v.__dict__) for v in views]


@router.post(
    "/parties/{party_id}/contacts",
    response_model=schemas.ContactCreateResponse,
    status_code=201,
)
def create_party_contact(
    party_id: uuid.UUID,
    body: schemas.ContactCreateRequest,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext, Depends(require_permission(perms.PARTY_CONTACTS_MANAGE))
    ],
) -> schemas.ContactCreateResponse:
    contact, warnings = contacts.handle_create_contact(
        session,
        context,
        party_id=party_id,
        purpose=body.purpose,
        contact_name=body.contact_name,
        phone=body.phone,
        email=body.email,
        is_primary=body.is_primary,
    )
    return schemas.ContactCreateResponse(
        contact=schemas.PartyContactResponse(**queries.contact_view(contact).__dict__),
        duplicate_warnings=_warning_responses(warnings),
    )


@router.patch(
    "/parties/{party_id}/contacts/{contact_id}",
    response_model=schemas.PartyContactResponse,
)
def update_party_contact(
    party_id: uuid.UUID,
    contact_id: uuid.UUID,
    body: schemas.ContactUpdateRequest,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext, Depends(require_permission(perms.PARTY_CONTACTS_MANAGE))
    ],
) -> schemas.PartyContactResponse:
    changes = {name: getattr(body, name) for name in body.model_fields_set}
    contact = contacts.handle_update_contact(
        session, context, party_id=party_id, contact_id=contact_id, changes=changes
    )
    return schemas.PartyContactResponse(**queries.contact_view(contact).__dict__)


@router.post(
    "/parties/{party_id}/contacts/{contact_id}/deactivate",
    response_model=schemas.PartyContactResponse,
)
def deactivate_party_contact(
    party_id: uuid.UUID,
    contact_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext, Depends(require_permission(perms.PARTY_CONTACTS_MANAGE))
    ],
) -> schemas.PartyContactResponse:
    contact = contacts.handle_set_contact_active(
        session, context, party_id=party_id, contact_id=contact_id, active=False
    )
    return schemas.PartyContactResponse(**queries.contact_view(contact).__dict__)


@router.post(
    "/parties/{party_id}/contacts/{contact_id}/activate",
    response_model=schemas.PartyContactResponse,
)
def activate_party_contact(
    party_id: uuid.UUID,
    contact_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext, Depends(require_permission(perms.PARTY_CONTACTS_MANAGE))
    ],
) -> schemas.PartyContactResponse:
    contact = contacts.handle_set_contact_active(
        session, context, party_id=party_id, contact_id=contact_id, active=True
    )
    return schemas.PartyContactResponse(**queries.contact_view(contact).__dict__)


@router.get("/parties/{party_id}/addresses", response_model=list[schemas.PartyAddressResponse])
def list_party_addresses(
    party_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[AuthorizationContext, Depends(require_permission(perms.PARTIES_READ))],
    limit: Limit = 50,
    offset: Offset = 0,
) -> list[schemas.PartyAddressResponse]:
    views = queries.list_addresses(session, context.org_id, party_id, limit=limit, offset=offset)
    return [schemas.PartyAddressResponse(**v.__dict__) for v in views]


@router.post(
    "/parties/{party_id}/addresses",
    response_model=schemas.PartyAddressResponse,
    status_code=201,
)
def create_party_address(
    party_id: uuid.UUID,
    body: schemas.AddressCreateRequest,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext, Depends(require_permission(perms.PARTY_ADDRESSES_MANAGE))
    ],
) -> schemas.PartyAddressResponse:
    address = addresses.handle_create_address(
        session,
        context,
        party_id=party_id,
        purpose=body.purpose,
        address_line1=body.address_line1,
        address_line2=body.address_line2,
        locality=body.locality,
        district=body.district,
        region=body.region,
        postal_code=body.postal_code,
        country_code=body.country_code,
        is_primary=body.is_primary,
    )
    return schemas.PartyAddressResponse(**queries.address_view(address).__dict__)


@router.patch(
    "/parties/{party_id}/addresses/{address_id}",
    response_model=schemas.PartyAddressResponse,
)
def update_party_address(
    party_id: uuid.UUID,
    address_id: uuid.UUID,
    body: schemas.AddressUpdateRequest,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext, Depends(require_permission(perms.PARTY_ADDRESSES_MANAGE))
    ],
) -> schemas.PartyAddressResponse:
    changes = {name: getattr(body, name) for name in body.model_fields_set}
    address = addresses.handle_update_address(
        session, context, party_id=party_id, address_id=address_id, changes=changes
    )
    return schemas.PartyAddressResponse(**queries.address_view(address).__dict__)


@router.post(
    "/parties/{party_id}/addresses/{address_id}/deactivate",
    response_model=schemas.PartyAddressResponse,
)
def deactivate_party_address(
    party_id: uuid.UUID,
    address_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext, Depends(require_permission(perms.PARTY_ADDRESSES_MANAGE))
    ],
) -> schemas.PartyAddressResponse:
    address = addresses.handle_set_address_active(
        session, context, party_id=party_id, address_id=address_id, active=False
    )
    return schemas.PartyAddressResponse(**queries.address_view(address).__dict__)


@router.post(
    "/parties/{party_id}/addresses/{address_id}/activate",
    response_model=schemas.PartyAddressResponse,
)
def activate_party_address(
    party_id: uuid.UUID,
    address_id: uuid.UUID,
    session: SessionDep,
    context: Annotated[
        AuthorizationContext, Depends(require_permission(perms.PARTY_ADDRESSES_MANAGE))
    ],
) -> schemas.PartyAddressResponse:
    address = addresses.handle_set_address_active(
        session, context, party_id=party_id, address_id=address_id, active=True
    )
    return schemas.PartyAddressResponse(**queries.address_view(address).__dict__)
