import hashlib
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional, List
from enum import Enum

class LeadStatus(Enum):
    DISCOVERED = "DISCOVERED"
    ENRICHED = "ENRICHED"
    VERIFIED = "VERIFIED"
    QUALIFIED = "QUALIFIED"
    SCORED = "SCORED"
    PERSONALIZED = "PERSONALIZED"
    DEMO_READY = "DEMO_READY"
    PENDING_APPROVAL = "PENDING_APPROVAL"
    SENT = "SENT"
    FAILED = "FAILED"
    DUPLICATE = "DUPLICATE"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    REPLIED = "REPLIED"
    DO_NOT_CONTACT = "DO_NOT_CONTACT"
    CONVERTED = "CONVERTED"
    COLD = "COLD"


@dataclass
class Lead:
    business_name: str
    category: str
    city: str
    phone: str
    # Optional fields with defaults
    address: Optional[str] = None
    website_url: Optional[str] = None
    website_status: Optional[str] = None
    email: Optional[str] = None
    instagram: Optional[str] = None
    facebook: Optional[str] = None
    lead_score: Optional[int] = None
    lead_tier: Optional[str] = None
    qualification_reason: Optional[str] = None
    demo_url: Optional[str] = None
    demo_status: Optional[str] = None
    email_message: Optional[str] = None
    whatsapp_message: Optional[str] = None
    approval_status: Optional[str] = None
    email_status: Optional[str] = None
    whatsapp_status: Optional[str] = None
    source_url: Optional[str] = None
    raw_data: Optional[str] = None
    status: LeadStatus = LeadStatus.DISCOVERED
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    updated_at: str = field(default_factory=lambda: datetime.now().isoformat())
    error_log: Optional[str] = None
    lead_id: Optional[str] = None
    quality_score: int = 0
    followup_count: int = 0
    last_contacted_at: Optional[str] = None


    def __post_init__(self):
        if self.lead_id is None:
            self.lead_id = self.generate_id()

    def generate_id(self) -> str:
        # Deterministic hash based on business_name + city + phone
        seed = f"{self.business_name}|{self.city}|{self.phone}".lower().strip()
        return hashlib.sha256(seed.encode()).hexdigest()
