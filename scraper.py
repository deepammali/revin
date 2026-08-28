import json
import re
from playwright.sync_api import sync_playwright, Page, BrowserContext
from html import unescape

class LinkedInScraper:
    def __init__(self, cookie_file: str):
        self.cookie_file = cookie_file
        self.browser = None
        self.context = None
        self.page = None

    def _load_cookies(self):
        try:
            with open(self.cookie_file, 'r') as f:
                cookies = json.load(f)
                valid_cookies = []
                for c in cookies:
                    if "url" in c:
                        valid_cookies.append(c)
                    elif "domain" in c and "path" in c:
                        valid_cookies.append(c)
                    else:
                        print(f"Warning: Invalid cookie {c} found. Skipping.")
                return valid_cookies
        except FileNotFoundError:
            print(f"Warning: {self.cookie_file} not found. Running without cookies.")
            return []

    def _clean_url(self, url: str) -> str:
        print(f'Cleaning url...')
        match = re.search(r"linkedin.com/in/([^/?]+)", url)
        if match:
            username = match.group(1)
            print(f'Cleaning url... Done.')
            return f"https://www.linkedin.com/in/{username}/"
        print(f'Cleaning url... Failed.')
        return url

    def _click_see_more(self, selector: str):
        # Helper to click "see more" button if it exists
        elements = self.page.locator(selector).all()
        for element in elements:
            if element.is_visible():
                element.click()

    def _extract_header(self, page: Page) -> dict:
        page.wait_for_selector(".text-attention", timeout=10000)
        name = page.locator(".text-attention").inner_text().strip()
        headline = page.locator(".text-body-medium").first.inner_text().strip()
        location = page.locator(".text-body-medium").nth(1).inner_text().strip()
        
        return {
            "name": name,
            "headline": headline,
            "location": location
        }

    def _extract_about(self, page: Page) -> str:
        # Wait for about section
        page.wait_for_selector(".about")
        about_text = page.locator(".about").inner_text().strip()
        self._click_see_more(".about__see-more") # Specific selector might vary, but common
        return page.locator(".about").inner_text().strip()

    def _extract_experience(self, page: Page) -> list:
        page.wait_for_selector(".experience")
        experience_items = []
        # Find all experience items (this selector might need adjustment based on actual LinkedIn DOM)
        items = page.locator(".experience__item").all()
        for item in items:
            title = item.locator(".experience__title").inner_text().strip()
            company = item.locator(".experience__company").inner_text().strip()
            description = item.locator(".experience__description").inner_text().strip()
            
            # Click 'see more' if present in description
            self._click_see_more(".experience__description__see-more")
            description = item.locator(".experience__description").inner_text().strip()
            
            experience_items.append({
                "title": title,
                "company": company,
                "description": description
            })
        return experience_items

    def _extract_education(self, page: Page) -> list:
        page.wait_for_selector(".education")
        education_items = []
        items = page.locator(".education__item").all()
        for item in items:
            school = item.locator(".education__school").inner_text().strip()
            degree = item.locator(".education__degree").inner_text().strip()
            education_items.append({
                "school": school,
                "degree": degree
            })
        return education_items

    def _extract_skills(self, page: Page) -> list:
        page.wait_for_selector(".skills")
        skills = []
        # Extracting skills might require specific selectors
        skill_elements = page.locator(".skills__item").all()
        for skill in skill_elements:
            skills.append(skill.inner_text().strip())
        return skills

    def _extract_recommendations(self, page: Page) -> list:
        try:
            page.wait_for_selector(".pv-recommendations-section", timeout=5000)
            recommendation_sections = page.locator(".pv-recommendations-section__snippet").all()
            recommendations = []
            for section in recommendation_sections:
                try:
                    content = section.locator(".pv-recommendations-section__snippet__text").all()
                    for rec in content:
                        text = rec.inner_text().strip()
                        if text:
                            recommendations.append({
                                "title": text
                            })
                except:
                    continue
            return recommendations
        except Exception as e:
            print(f"Recommendations extraction error: {e}")
            return []

    def _extract_projects(self, page: Page) -> list:
        try:
            page.wait_for_selector(".tasks-panels-section", timeout=5000)
            project_sections = page.locator(".tasks-panels-section__snippet__text").all()
            projects = []
            for section in project_sections:
                if section.is_visible():
                    projects.append(section.inner_text().strip())
            return projects
        except Exception as e:
            print(f"Projects extraction error: {e}")
            return []

    def _extract_honors(self, page: Page) -> list:
        try:
            page.wait_for_selector(".pv-honors-section", timeout=5000)
            honors_items = page.locator(".pv-honors-section__snippet__subtitle").all()
            honors = []
            for item in honors_items:
                text = item.inner_text().strip()
                if text:
                    honors.append(text)
            return honors
        except Exception as e:
            print(f"Honors extraction error: {e}")
            return []

    def _extract_contact_info(self, page: Page) -> dict:
        try:
            # Wait for contact buttons/section
            page.wait_for_selector(".pv-contact-options-section", timeout=5000)
            contact_info = {}
            
            # Try to extract contact method icons/links
            contact_elements = page.locator(".pv-contact-options").all()
            for element in contact_elements:
                btns = element.locator(".pv-contact-options-row").all()
                for btn in btns:
                    link = btn.locator(".pv-contact-options-link").first
                    if link.is_enabled():
                        contact_info[link.get_attribute("type")] = link.inner_text()
            return contact_info
        except Exception:
            return {}

    def _extract_profile_picture(self, page: Page) -> dict:
        try:
            # Try multiple selectors for profile picture
            image_selectors = [
                ".profile-image__image",
                ".profile-image__image",
                "[data-fid-id='image']",
                "img.pv-profile-image__image__thumb"
            ]
            
            image_dict = {}
            for selector in image_selectors:
                try:
                    image_src = page.locator(selector).first.get_attribute("src")
                    if image_src:
                        parts = image_src.split()
                        image_dict["url"] = parts[0]
                        image_dict["width"] = parts[1] if parts[1] else image_src
                        image_dict["height"] = parts[2] if parts[2] else image_src
                        return image_dict
                except:
                    continue
            return image_dict
        except Exception:
            return {}

    def scrape_profile(self, url: str) -> dict:
        clean_url = self._clean_url(url)
        
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context()
            
            cookies = self._load_cookies()
            if cookies:
                for cookie in cookies:
                    if "sameSite" in cookie:
                        if cookie["sameSite"] == 0:
                            cookie["sameSite"] = "None"
                        elif cookie["sameSite"] == 1:
                            cookie["sameSite"] = "Lax"
                        elif cookie["sameSite"] == 256:
                            cookie["sameSite"] = "Strict"
                context.add_cookies(cookies)
            
            page = context.new_page()
            page.goto(clean_url)
            
            # Wait for main content to load
            page.wait_for_selector(".pv-text-bold")
            
            # Scroll to ensure lazy-loaded content renders
            page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            page.wait_for_timeout(1000)
            
            # Extract all sections
            header = self._extract_header(page)
            about = self._extract_about(page)
            experience = self._extract_experience(page)
            education = self._extract_education(page)
            skills = self._extract_skills(page)
            
            recommendations = self._extract_recommendations(page)
            projects = self._extract_projects(page)
            honors = self._extract_honors(page)
            contact = self._extract_contact_info(page)
            profile_picture = self._extract_profile_picture(page)
            
            result = {
                "url": clean_url,
                "header": header,
                "about": about,
                "experience": experience,
                "education": education,
                "skills": skills,
                "recommendations": recommendations,
                "projects": projects,
                "honors": honors,
                "contact_info": contact,
                "profile_picture": profile_picture,
                "status": "complete" if result["status"] == "complete" else "partial"
            }
            
            browser.close()
            return result

if __name__ == "__main__":
    # The user and context suggests using cookies.json
    # For now, we'll try to run it with a standard URL
    scraper = LinkedInScraper("cookies.json")
    print(json.dumps(scraper.scrape_profile("https://www.linkedin.com/in/william-gates/"), indent=2))
