import json
import logging
import sys
from pathlib import Path

from scraper import LinkedInScraper

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


def main():
    if len(sys.argv) < 2:
        print("Usage: python main.py <linkedin_url> [cookie_file]")
        sys.exit(1)

    url = sys.argv[1]
    cookie_file = sys.argv[2] if len(sys.argv) > 2 else "cookies.json"

    if not Path(cookie_file).exists():
        logger.error(f"Cookie file not found: {cookie_file}")
        sys.exit(1)

    scraper = LinkedInScraper(cookie_file)
    logger.info(f"Starting scrape for: {url}")
    result = scraper.scrape_profile(url)

    if result.success and result.profile:
        output = result.profile.to_dict()
        print(json.dumps(output, indent=2, ensure_ascii=False))

        with open("response.json", "w") as f:
            json.dump(output, f, indent=2, ensure_ascii=False)
        logger.info(f"Response saved to response.json with status: {result.profile.metadata.status}")
    else:
        output = {
            "url": url,
            "status": "failed",
            "error": result.error,
            "failure_reason": result.failure_reason,
            "diagnostics": result.diagnostics,
        }
        print(json.dumps(output, indent=2, ensure_ascii=False))

        with open("response.json", "w") as f:
            json.dump(output, f, indent=2, ensure_ascii=False)
        logger.error(f"Scraping failed: {result.error}")
        sys.exit(1)


if __name__ == "__main__":
    main()