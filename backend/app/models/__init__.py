"""ORM models for Ovulite database — import all models so Alembic picks them up."""

from app.models.animal_status_change import AnimalStatusChange
from app.models.anomaly import Anomaly
from app.models.client_report import ClientReport
from app.models.configuration_snapshot import ConfigurationSnapshot
from app.models.submission_key import SubmissionKey
from app.models.previous_tag import PreviousTag
from app.models.controlled_list import ControlledListItem
from app.models.reported_figure import ReportedFigure
from app.models.insemination_calving import InseminationCalving
from app.models.bell_mark import BellMark
from app.models.audit_event import AuditEvent
from app.models.donor import Donor
from app.models.embryo import Embryo
from app.models.embryo_ai_assessment import EmbryoAIAssessment
from app.models.embryo_image import EmbryoImage
from app.models.et_transfer import ETTransfer
from app.models.ivf_batch import IVFBatch
from app.models.laboratory import Laboratory
from app.models.client import Client
from app.models.client_order import ClientOrder, ClientOrderLine
from app.models.order_delivery import OrderDelivery
from app.models.consultation import ConsultationRequest
from app.models.account_link import AccountLink
from app.models.match_recommendation import MatchRecommendation
from app.models.public_inquiry import PublicInquiry
from app.models.review_flag import ReviewFlag
from app.models.insemination import InseminationCheck, InseminationCycle, InseminationTreatment
from app.models.ivm_batch import IVMBatch
from app.models.embryo_observation import EmbryoObservation
from app.models.embryo_bank import BankStockCount, EmbryoMove, EmbryoThaw, StorageLocation
from app.models.public_page_visit import PublicPageVisit
from app.models.model_version import ModelVersion
from app.models.qc_run import QCRun
from app.models.retrain_request import RetrainRequest
from app.models.opu_session import OPUSession
from app.models.opu_session_donor import OPUSessionDonor
from app.models.organization import Organization, OrganizationInvitation, OrganizationMembership
from app.models.prediction import Prediction
from app.models.protocol import Protocol
from app.models.protocol_log import ProtocolLog
from app.models.protocol_step import ProtocolStep
from app.models.synchronization_enrollment import SynchronizationEnrollment
from app.models.planned_transfer import PlannedTransfer
from app.models.recipient import Recipient
from app.models.recipient_evaluation import RecipientEvaluation
from app.models.record_correction import RecordCorrection
from app.models.pregnancy_check import PregnancyCheck
from app.models.calving_record import CalvingRecord
from app.models.sire import Sire
from app.models.technician import Technician
from app.models.token_blacklist import RevokedToken
from app.models.user import User
from app.models.literature import LiteratureDocument
from app.models.literature_chunk import LiteratureChunk
from app.models.case_metadata import CaseMetadata, CaseAudit
from app.models.intake_governance import EmbryoIdentifier, IntakeRevision
from app.models.intake_batch import IntakeBatch, TransferProvenance

__all__ = [
    "Anomaly",
    "AuditEvent",
    "Donor",
    "Embryo",
    "EmbryoAIAssessment",
    "EmbryoImage",
    "ETTransfer",
    "IVFBatch",
    "Laboratory",
    "Client",
    "PlannedTransfer",
    "ClientOrder",
    "ClientOrderLine",
    "OrderDelivery",
    "ConsultationRequest",
    "AccountLink",
    "MatchRecommendation",
    "PublicInquiry",
    "ReviewFlag",
    "InseminationCycle",
    "InseminationTreatment",
    "InseminationCheck",
    "IVMBatch",
    "EmbryoObservation",
    "EmbryoMove",
    "EmbryoThaw",
    "BankStockCount",
    "PublicPageVisit",
    "QCRun",
    "ModelVersion",
    "RetrainRequest",
    "AnimalStatusChange",
    "ClientReport",
    "ConfigurationSnapshot",
    "SubmissionKey",
    "PreviousTag",
    "ControlledListItem",
    "ReportedFigure",
    "InseminationCalving",
    "BellMark",
    # Registered with the mapper by being imported here; exported so the import is not mistaken for unused.
    "LiteratureChunk",
    "CaseMetadata",
    "CaseAudit",
    "EmbryoIdentifier",
    "IntakeRevision",
    "StorageLocation",
    "OPUSession",
    "OPUSessionDonor",
    "Organization",
    "OrganizationInvitation",
    "OrganizationMembership",
    "Prediction",
    "Protocol",
    "ProtocolLog",
    "ProtocolStep",
    "SynchronizationEnrollment",
    "Recipient",
    "RecipientEvaluation",
    "RecordCorrection",
    "PregnancyCheck",
    "CalvingRecord",
    "RevokedToken",
    "Sire",
    "Technician",
    "User",
    "LiteratureDocument",
    "IntakeBatch",
    "TransferProvenance",
]
