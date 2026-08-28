# LinkedIn Profile Scraper
A Python-based tool to extract profile details from LinkedIn using Playwright.

## Features
- Extract header info (name, headline, location, profile picture)
- Extract "About" section (with "See More" expansion)
- Extract Experience (with bullet point expansion and scrolling)
- Extract Education
- Extract Skills
- Extract Honors & Awards / Certifications
- Session management with persistent cookies

## Requirements
```bash
pip install playwright pytest
playwright install
```

## Setup
1. Save your LinkedIn cookies:
   - Log into LinkedIn in a browser
   - Use `EditThisCookie` extension or browser DevTools
   - Export cookies to `cookies.json`

2. Run the scraper:
   ```bash
   python main.py <linkedin_url>
   ```

## Project Structure
```
revin/
├── scraper.py      # Main scraper class
├── main.py         # Entry point
├── cookies.json    # (Optional) User session cookies
└── README.md       # This file
```

## API Usage
```python
from scraper import LinkedInScraper

scraper = LinkedInScraper("cookies.json")
profile = scraper.scrape_profile("https://www.linkedin.com/in/username/")
print(profile)
```

## Architecture
- **Phase 1:** Setup (browser initialization, cookie loading)
- **Phase 2:** Core scraping engine
- **Phase 3:** Component-based extraction (Header, About, Experience...)
- **Phase 4:** Refinement (pagination, scrolling, dynamic content)