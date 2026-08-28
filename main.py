import sys
import json
from scraper import LinkedInScraper

def main():
    if len(sys.argv) < 2:
        print("Usage: python main.py <linkedin_url>")
        sys.exit(1)
    
    url = sys.argv[1]
    scraper = LinkedInScraper("cookies.json")
    print(f"Starting Scrape Profile Service: {url}\n")
    result = scraper.scrape_profile(url)
    
    print(json.dumps(result, indent=2))

if __name__ == "__main__":
    main()
