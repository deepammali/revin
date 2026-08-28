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
        match = re.search(r"linkedin\.com/in/([^/?]+)", url)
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
                break  # Only click the first one

    def _extract_header(self, page: Page) -> dict:
        try:
            page.wait_for_selector(".text-attention", timeout=10000)
            name = page.locator(".text-attention").inner_text().strip()
            
            # Get headline - first .text-body-medium after name
            headline_elements = page.locator(".text-body-medium").all()
            headline = ""
            location = ""
            
            for i, elem in enumerate(headline_elements):
                text = elem.inner_text().strip()
                if i == 0:
                    headline = text
                elif i == 1 and text:
                    location = text
            
            return {
                "name": name,
                "headline": headline,
                "location": location
            }
        except Exception as e:
            print(f"Header extraction error: {e}")
            return {
                "name": "",
                "headline": "",
                "location": ""
            }

    def _extract_about(self, page: Page) -> str:
        try:
            # Wait for about section
            page.wait_for_selector(".about", timeout=10000)
            about_text = page.locator(".about").inner_text().strip()
            
            # Click 'see more' if present
            see_more_elements = page.locator(".about__see-more, .see-more-more, .see-more").all()
            for elem in see_more_elements:
                if elem.is_visible():
                    elem.click()
                    page.wait_for_timeout(500)
                    break
            
            # Get full text again
            about_text = page.locator(".about").inner_text().strip()
            return about_text
        except Exception as e:
            print(f"About extraction error: {e}")
            return ""

    def _extract_experience(self, page: Page) -> list:
        try:
            page.wait_for_selector(".experience", timeout=10000)
            experience_items = []
            
            # Find all experience items
            items = page.locator(".experience__item, .experience-section__item, .pv-experience-section__item").all()
            for item in items:
                title = item.locator(".experience__title, .experience-section__title, .pv-experience-section__title").first.inner_text().strip()
                company = item.locator(".experience__company, .experience-section__company, .pv-experience-section__company").first.inner_text().strip()
                description = item.locator(".experience__description, .experience-section__description, .pv-experience-section__description").first.inner_text().strip()
                
                # Click 'see more' if present in description
                desc_see_more = item.locator(".experience__description__see-more, .experience-section__description__see-more, .pv-experience-section__description__see-more").first
                if desc_see_more.is_visible():
                    desc_see_more.click()
                    page.wait_for_timeout(500)
                    description = item.locator(".experience__description, .experience-section__description, .pv-experience-section__description").first.inner_text().strip()
                
                if title or company:  # Only add if there's content
                    experience_items.append({
                        "title": title,
                        "company": company,
                        "description": description
                    })
            return experience_items
        except Exception as e:
            print(f"Experience extraction error: {e}")
            return []

    def _extract_education(self, page: Page) -> list:
        try:
            page.wait_for_selector(".education", timeout=10000)
            education_items = []
            
            items = page.locator(".education__item, .education-section__item, .pv-education-section__item").all()
            for item in items:
                school = item.locator(".education__school, .education-section__school, .pv-education-section__school").first.inner_text().strip()
                degree = item.locator(".education__degree, .education-section__degree, .pv-education-section__degree").first.inner_text().strip()
                
                if school or degree:
                    education_items.append({
                        "school": school,
                        "degree": degree
                    })
            return education_items
        except Exception as e:
            print(f"Education extraction error: {e}")
            return []

    def _extract_skills(self, page: Page) -> list:
        try:
            page.wait_for_selector(".skills", timeout=10000)
            skills = []
            
            skill_elements = page.locator(".skills__item, .skills-section__item, .pv-skills-section__item").all()
            for skill in skill_elements:
                skill_text = skill.inner_text().strip()
                if skill_text:
                    skills.append(skill_text)
            return skills
        except Exception as e:
            print(f"Skills extraction error: {e}")
            return []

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
                "[data-fid-id='image']",
                "img.pv-profile-image__image__thumb",
                ".profile-image__image__thumb"
            ]
            
            image_dict = {}
            for selector in image_selectors:
                try:
                    image_elem = page.locator(selector).first
                    if image_elem.is_visible():
                        image_src = image_elem.get_attribute("src")
                        if image_src:
                            image_dict["url"] = image_src
                            image_dict["width"] = image_elem.get_attribute("width") or "0"
                            image_dict["height"] = image_elem.get_attribute("height") or "0"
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
            page.wait_for_selector(".pv-text-bold", timeout=10000)
            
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
                "status": "complete"
            }
            
            browser.close()
            return result

if __name__ == "__main__":
    # The user and context suggests using cookies.json
    # For now, we'll try to run it with a standard URL
    scraper = LinkedInScraper("cookies.json")
    print(json.dumps(scraper.scrape_profile("https://www.linkedin.com/in/william-gates/"), indent=2))
