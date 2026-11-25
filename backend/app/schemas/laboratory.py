"""Schemas for the Laboratory (site) entity."""

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, field_validator

from app.models.laboratory import SITE_TYPES
from app.schemas.rules import ContactEmail, ContactPhone


class LaboratoryFields(BaseModel):
    name: str
    code: Optional[str] = None
    site_type: Optional[str] = None
    address: Optional[str] = None
    city: Optional[str] = None
    country: Optional[str] = None
    contact_name: Optional[str] = None
    contact_phone: Optional[str] = None
    contact_email: Optional[str] = None
    active: bool = True
    notes: Optional[str] = None
    # SRS FR2.33 (migration 046): a site that keeps animals is in the farms register (a Farm always is).
    is_farm: bool = False
    # SRS FR2.33, FR2.51 (Phase 4c): the client a farm belongs to, where known.
    client_id: Optional[int] = None


class LaboratoryBase(LaboratoryFields):
    """The rules a new record meets. Responses use the fields alone (PLAN 2.6, like ETTransferFields): a stored
    row that breaks a rule written later must still be readable, not turn its list into a server error."""

    contact_phone: ContactPhone = None
    contact_email: ContactEmail = None

    @field_validator("name")
    @classmethod
    def name_not_blank(cls, v: str) -> str:
        cleaned = (v or "").strip()
        if not cleaned:
            raise ValueError("Laboratory name cannot be blank")
        # Trimmed on the way in, because the free-text column this replaces
        # accumulated " DZF" and "DZF " as separate sites.
        return cleaned

    @field_validator("site_type")
    @classmethod
    def known_site_type(cls, v: Optional[str]) -> Optional[str]:
        if v is not None and v not in SITE_TYPES:
            raise ValueError(f"site_type must be one of {', '.join(SITE_TYPES)}")
        return v


class LaboratoryCreate(LaboratoryBase):
    model_config = ConfigDict(extra="forbid")  # unknown fields are refused (SEC-14)


class LaboratoryUpdate(BaseModel):
    """Every field optional, but each one that exists on the base must appear
    here too — a field missing from an Update schema is silently dropped on PUT.
    """
    model_config = ConfigDict(extra="forbid")  # unknown fields are refused (SEC-14)

    name: Optional[str] = None
    code: Optional[str] = None
    site_type: Optional[str] = None
    is_farm: Optional[bool] = None
    client_id: Optional[int] = None
    address: Optional[str] = None
    city: Optional[str] = None
    country: Optional[str] = None
    contact_name: Optional[str] = None
    contact_phone: Optional[str] = None
    contact_email: Optional[str] = None
    active: Optional[bool] = None
    notes: Optional[str] = None

    _name_not_blank = field_validator("name")(
        lambda cls, v: v if v is None else LaboratoryBase.name_not_blank(v)
    )
    _known_site_type = field_validator("site_type")(
        lambda cls, v: LaboratoryBase.known_site_type(v)
    )


class LaboratoryResponse(LaboratoryFields):
    version: Optional[int] = None  # send it back as ?version= when saving (SRS REL-8, migration 028)
    model_config = ConfigDict(from_attributes=True)

    laboratory_id: int
    organization_id: int
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class LaboratoryUsage(BaseModel):
    """How many records point at a site.

    Shown before deactivation so the operator knows what they are hiding, and
    used to refuse a hard delete on a site with history.
    """

    laboratory_id: int
    name: str
    transfers: int
    opu_sessions: int
    recipients: int
    inseminations: int = 0
