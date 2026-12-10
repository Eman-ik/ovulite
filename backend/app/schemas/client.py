"""Pydantic schemas for clients (migration 023, SRS FR2.51)."""
from datetime import date, datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.rules import ContactEmail, ContactPhone, RecordDate


class ClientFields(BaseModel):
    """A client as stored, with no input rules (responses use this, PLAN 2.6)."""

    code: Optional[str] = None  # CL-1, CL-2 ...: given by the server (migration 060, DEC-171)
    source_code: Optional[str] = None  # the dataset's own id, when the client came from it
    name: str
    also_recorded_as: Optional[str] = None
    active: bool = True
    notes: Optional[str] = None


class ClientContact(BaseModel):
    contact_name: Optional[str] = Field(default=None, max_length=200)
    contact_phone: ContactPhone = None
    contact_email: ContactEmail = None


class ClientCreate(ClientContact):
    model_config = ConfigDict(extra="forbid")  # unknown fields are refused (SEC-14); the code is the server's (DEC-171)
    name: str = Field(min_length=1, max_length=200)
    also_recorded_as: Optional[str] = None
    active: bool = True
    notes: Optional[str] = None

    @field_validator("name")
    @classmethod
    def name_is_not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("A client needs a name")
        return value.strip()


class ClientUpdate(ClientContact):
    model_config = ConfigDict(extra="forbid")  # unknown fields are refused (SEC-14); the code is the server's (DEC-171)
    name: Optional[str] = Field(default=None, min_length=1, max_length=200)
    also_recorded_as: Optional[str] = None
    active: Optional[bool] = None
    notes: Optional[str] = None


class ClientResponse(ClientFields):
    version: Optional[int] = None  # send it back as ?version= when saving (SRS REL-8, migration 028)
    client_id: int
    # Personal data (DATA_PROTECTION.md): filled for administrators only, empty for everyone else.
    contact_name: Optional[str] = None
    contact_phone: Optional[str] = None
    contact_email: Optional[str] = None
    transfers: int = 0
    farms: list[str] = []
    # SRS FR10.13 (migration 051): consent to research use, with its date.
    research_consent: bool = False
    research_consent_on: Optional[date] = None
    research_consent_note: Optional[str] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class ResearchConsent(BaseModel):
    """SRS FR10.13: the client's consent to research use, given or withdrawn, with its date."""
    model_config = ConfigDict(extra="forbid")
    given: bool
    consent_on: Optional[RecordDate] = None
    note: Optional[str] = Field(default=None, max_length=2000)
