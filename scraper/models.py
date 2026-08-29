from datetime import datetime
from typing import Dict, List, Optional, Any
from pydantic import BaseModel, Field


class Header(BaseModel):
    name: str = ""
    headline: str = ""
    location: str = ""
    profile_picture_url: str = ""


class ExperienceItem(BaseModel):
    title: str = ""
    company: str = ""
    location: str = ""
    start_date: str = ""
    end_date: str = ""
    description: str = ""
    duration: str = ""
    employment_type: str = ""


class EducationItem(BaseModel):
    school: str = ""
    degree: str = ""
    field_of_study: str = ""
    start_date: str = ""
    end_date: str = ""
    grade: str = ""
    activities: str = ""


class SkillItem(BaseModel):
    name: str = ""
    proficiency: str = ""


class Recommendation(BaseModel):
    recommender_name: str = ""
    recommender_title: str = ""
    recommender_company: str = ""
    text: str = ""
    relationship: str = ""


class Project(BaseModel):
    name: str = ""
    description: str = ""
    url: str = ""
    start_date: str = ""
    end_date: str = ""
    members: List[str] = []


class Honor(BaseModel):
    title: str = ""
    issuer: str = ""
    date: str = ""
    description: str = ""


class ContactInfo(BaseModel):
    email: str = ""
    phone: str = ""
    twitter: str = ""
    website: str = ""
    linkedin: str = ""
    has_contact_link: bool = False


class ExtractionMetadata(BaseModel):
    timestamp: str = Field(default_factory=lambda: datetime.utcnow().isoformat())
    url: str = ""
    status: str = "pending"
    extracted_fields: List[str] = []
    warnings: List[str] = []
    selector_version: str = "1.0"
    duration_ms: int = 0


class ProfileData(BaseModel):
    header: Header = Field(default_factory=Header)
    about: str = ""
    experience: List[ExperienceItem] = []
    education: List[EducationItem] = []
    skills: List[SkillItem] = []
    recommendations: List[Recommendation] = []
    projects: List[Project] = []
    honors: List[Honor] = []
    contact_info: ContactInfo = Field(default_factory=ContactInfo)
    metadata: ExtractionMetadata = Field(default_factory=ExtractionMetadata)

    def to_dict(self) -> Dict[str, Any]:
        return self.model_dump(exclude_none=True)

    def mark_field_extracted(self, field: str):
        if field not in self.metadata.extracted_fields:
            self.metadata.extracted_fields.append(field)

    def add_warning(self, warning: str):
        self.metadata.warnings.append(warning)


class ScrapeResult(BaseModel):
    success: bool = False
    profile: Optional[ProfileData] = None
    error: Optional[str] = None
    failure_reason: Optional[str] = None
    diagnostics: Dict[str, Any] = {}