"""mdm error taxonomy (P0.2 D10). Pure subclasses of the platform taxonomy.
A foreign resource is indistinguishable from a missing one: *_not_found never
leaks cross-tenant existence (Batch K pattern)."""

from __future__ import annotations

from pyrb.platform.errors import AppError


class PartyNotFoundError(AppError):
    status_code = 404
    code = "mdm.party_not_found"
    title = "Party Not Found"
    safe_detail = "The party does not exist in this organization."


class PartyInvalidError(AppError):
    status_code = 422
    code = "mdm.party_invalid"
    title = "Invalid Party"
    safe_detail = "The party fields do not satisfy the validation rules."


class PartyConflictError(AppError):
    status_code = 409
    code = "mdm.party_conflict"
    title = "Party Conflict"
    safe_detail = "A party with that external reference already exists in this organization."


class PartyInactiveError(AppError):
    status_code = 409
    code = "mdm.party_inactive"
    title = "Party Inactive"
    safe_detail = "The party is inactive; reactivate it before modifying its records."


class RoleInvalidError(AppError):
    status_code = 400
    code = "mdm.role_invalid"
    title = "Invalid Business Role"
    safe_detail = "The business role code is not in the controlled catalogue."


class RoleConflictError(AppError):
    status_code = 409
    code = "mdm.role_conflict"
    title = "Role Assignment Conflict"
    safe_detail = "The role assignment was modified concurrently; refresh and retry."


class PartyRoleNotFoundError(AppError):
    status_code = 404
    code = "mdm.party_role_not_found"
    title = "Party Role Not Found"
    safe_detail = "The role assignment does not exist for this party."


class ContactInvalidError(AppError):
    status_code = 422
    code = "mdm.contact_invalid"
    title = "Invalid Contact"
    safe_detail = "The contact fields do not satisfy the validation rules."


class PartyContactNotFoundError(AppError):
    status_code = 404
    code = "mdm.party_contact_not_found"
    title = "Contact Not Found"
    safe_detail = "The contact does not exist for this party."


class AddressInvalidError(AppError):
    status_code = 422
    code = "mdm.address_invalid"
    title = "Invalid Address"
    safe_detail = "The address fields do not satisfy the validation rules."


class PartyAddressNotFoundError(AppError):
    status_code = 404
    code = "mdm.party_address_not_found"
    title = "Address Not Found"
    safe_detail = "The address does not exist for this party."
