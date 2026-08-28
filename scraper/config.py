from dataclasses import dataclass, field
from typing import Dict, List, Optional


@dataclass
class SelectorConfig:
    header_name: List[str] = field(default_factory=list)
    header_headline: List[str] = field(default_factory=list)
    header_location: List[str] = field(default_factory=list)
    about_section: List[str] = field(default_factory=list)
    about_see_more: List[str] = field(default_factory=list)
    experience_items: List[str] = field(default_factory=list)
    experience_title: List[str] = field(default_factory=list)
    experience_company: List[str] = field(default_factory=list)
    experience_description: List[str] = field(default_factory=list)
    experience_see_more: List[str] = field(default_factory=list)
    education_items: List[str] = field(default_factory=list)
    education_school: List[str] = field(default_factory=list)
    education_degree: List[str] = field(default_factory=list)
    skills_items: List[str] = field(default_factory=list)
    recommendations_section: str = ".pv-recommendations-section"
    projects_section: str = ".tasks-panels-section"
    honors_section: str = ".pv-honors-section"
    contact_section: str = ".pv-contact-options-section"
    profile_image: List[str] = field(default_factory=list)

    def __post_init__(self):
        if not self.header_name:
            self.header_name = [
                "h1.top-card-layout__title",
                "h1.text-attention",
                "h1",
            ]
        if not self.header_headline:
            self.header_headline = [
                ".top-card-layout__headline",
                ".text-body-medium",
            ]
        if not self.header_location:
            self.header_location = [
                ".top-card-layout__location",
                ".text-body-medium:has-text(',')",
                "span:has-text(',')",
            ]
        if not self.about_section:
            self.about_section = [
                "#about",
                ".about",
                "section:has-text('About')",
                ".pv-about-section",
            ]
        if not self.about_see_more:
            self.about_see_more = [
                "button:has-text('see more')",
                "button:has-text('See more')",
                ".see-more",
                "button[aria-label*='more']",
            ]
        if not self.experience_items:
            self.experience_items = [
                ".experience__item",
                ".experience-section__item",
                ".pv-experience-section__item",
                "section:has-text('Experience') li",
            ]
        if not self.experience_title:
            self.experience_title = [
                ".experience__title",
                ".experience-section__title",
                ".pv-experience-section__title",
                "h3",
                ".t-bold",
            ]
        if not self.experience_company:
            self.experience_company = [
                ".experience__company",
                ".experience-section__company",
                ".pv-experience-section__company",
                ".t-14",
            ]
        if not self.experience_description:
            self.experience_description = [
                ".experience__description",
                ".experience-section__description",
                ".pv-experience-section__description",
                "p",
            ]
        if not self.experience_see_more:
            self.experience_see_more = [
                "button:has-text('see more')",
                "button:has-text('Show more')",
                ".see-more",
            ]
        if not self.education_items:
            self.education_items = [
                ".education__item",
                ".education-section__item",
                ".pv-education-section__item",
                "section:has-text('Education') li",
            ]
        if not self.education_school:
            self.education_school = [
                ".education__school",
                ".education-section__school",
                ".pv-education-section__school",
                "h3",
            ]
        if not self.education_degree:
            self.education_degree = [
                ".education__degree",
                ".education-section__degree",
                ".pv-education-section__degree",
                ".t-14",
            ]
        if not self.skills_items:
            self.skills_items = [
                ".skills__item",
                ".skills-section__item",
                ".pv-skills-section__item",
                "section:has-text('Skills') li",
            ]
        if not self.profile_image:
            self.profile_image = [
                "img.top-card-layout__entity-image",
                "img.top-card__profile-image",
                ".profile-image__image",
                "[data-fid-id='image']",
                "img.pv-profile-image__image__thumb",
                ".profile-image__image__thumb",
            ]


@dataclass
class BrowserConfig:
    headless: bool = True
    timeout: int = 15000
    wait_timeout: int = 10000
    scroll_pause: int = 1000
    user_agent: str = (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    )
    viewport: Dict[str, int] = field(default_factory=lambda: {"width": 1920, "height": 1080})
    locale: str = "en-US"
    timezone_id: str = "America/Los_Angeles"


@dataclass
class ScraperConfig:
    selectors: SelectorConfig = field(default_factory=SelectorConfig)
    browser: BrowserConfig = field(default_factory=BrowserConfig)
    max_retries: int = 3
    retry_delay: float = 2.0
    rate_limit_delay: float = 3.0


DEFAULT_CONFIG = ScraperConfig()