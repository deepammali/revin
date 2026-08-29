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
                "h1[class*='title']",
                ".pv-top-card--list h1",
                "h1",
            ]
        if not self.header_headline:
            self.header_headline = [
                ".top-card-layout__headline",
                ".text-body-medium",
                ".pv-top-card--list .text-body-medium",
            ]
        if not self.header_location:
            self.header_location = [
                ".top-card-layout__location",
                ".text-body-medium:has-text(',')",
                "span:has-text(',')",
            ]
        if not self.about_section:
            self.about_section = [
                "section[data-section='summary'] .core-section-container__content",
                "section[data-section='about'] .core-section-container__content",
                "section[data-section='about'] .show-more-less-text__text--less",
                "section[data-section='about'] p",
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
                'a[href*="/edit/forms/position/"]',
                "section.experience-education .visible-list li.profile-section-card",
                "section[data-section='experience'] li.experience-item",
                "section[data-section='experience'] li",
                "#experience-section li",
                ".experience__item",
                ".experience-section__item",
                ".pv-experience-section__item",
                "section:has-text('Experience') li",
            ]
        if not self.experience_title:
            self.experience_title = [
                "p._02484ad3:first-child",
                "span.experience-item__title",
                "span[class*='title']",
                ".experience__title",
                ".experience-section__title",
                ".pv-experience-section__title",
                "h3",
                ".t-bold",
            ]
        if not self.experience_company:
            self.experience_company = [
                "p._02484ad3:nth-child(2)",
                "h3",
                "span.experience-item__subtitle",
                "span[class*='subtitle']",
                "p[class*='company']",
                ".experience__company",
                ".experience-section__company",
                ".pv-experience-section__company",
                ".t-14",
            ]
        if not self.experience_description:
            self.experience_description = [
                ".show-more-less-text__text--less",
                "p[class*='description']",
                "p",
                ".experience__description",
                ".experience-section__description",
                ".pv-experience-section__description",
            ]
        if not self.experience_see_more:
            self.experience_see_more = [
                "button:has-text('see more')",
                "button:has-text('Show more')",
                ".see-more",
            ]
        if not self.education_items:
            self.education_items = [
                "section[data-section='education'] li.education__list-item",
                "section[data-section='education'] li",
                "#education-section li",
                ".education__item",
                ".education-section__item",
                ".pv-education-section__item",
                "section:has-text('Education') li",
            ]
        if not self.education_school:
            self.education_school = [
                "h3.education__school-name",
                "h3[class*='school']",
                "h3",
                ".education__school",
                ".education-section__school",
                ".pv-education-section__school",
            ]
        if not self.education_degree:
            self.education_degree = [
                "span.education__item--degree-name",
                "span[class*='degree']",
                "p[class*='degree']",
                ".education__degree",
                ".education-section__degree",
                ".pv-education-section__degree",
            ]
        if not self.skills_items:
            self.skills_items = [
                "section[data-section='skills'] span.mr1",
                "section[data-section='skills'] li span[class*='bold']",
                "section[data-section='skills'] li span",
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
class RateLimitConfig:
    daily_limit: int = 50
    hourly_limit: int = 10
    min_delay_seconds: float = 5.0
    max_delay_seconds: float = 15.0


@dataclass
class AuthConfig:
    storage_state_path: str = "storage_state.json"
    cookie_file: str = "cookies.json"
    auto_save_session: bool = True
    headless: bool = True
    login_timeout: int = 60000
    max_login_retries: int = 3
    email_selector: str = "#username"
    password_selector: str = "#password"
    submit_selector: str = 'button[type="submit"]'
    remember_selector: str = 'input[name="rememberMeOptIn"]'


@dataclass
class ScraperConfig:
    selectors: SelectorConfig = field(default_factory=SelectorConfig)
    browser: BrowserConfig = field(default_factory=BrowserConfig)
    rate_limit: RateLimitConfig = field(default_factory=RateLimitConfig)
    auth: AuthConfig = field(default_factory=AuthConfig)
    max_retries: int = 3
    retry_delay: float = 2.0
    auto_save: bool = True


DEFAULT_CONFIG = ScraperConfig()
