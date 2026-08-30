from dataclasses import dataclass, field
from typing import Dict, List


@dataclass
class SelectorConfig:
    about_section: List[str] = field(default_factory=list)
    about_see_more: List[str] = field(default_factory=list)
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
class AuthConfig:
    storage_state_path: str = "storage_state.json"
    cookie_file: str = "cookies.json"
    headless: bool = True


@dataclass
class ScraperConfig:
    selectors: SelectorConfig = field(default_factory=SelectorConfig)
    browser: BrowserConfig = field(default_factory=BrowserConfig)
    auth: AuthConfig = field(default_factory=AuthConfig)


DEFAULT_CONFIG = ScraperConfig()
