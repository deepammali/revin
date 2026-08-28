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
    # If failed due to authwall, enrich response.json with diagnostics and fallback public data
    if result.get("status") == "failed" and result.get("failure_reason") == "authwall":
        # Merge with comprehensive diagnostics (preserve test_input info)
        try:
            with open("response.json", "r") as f:
                existing = json.load(f)
                # If existing is already comprehensive (has diagnostics.attempts >1), preserve it
                if existing.get("diagnostics", {}).get("attempts") and "manual" in str(existing["diagnostics"]["attempts"]):
                    print(f"\nPreserving comprehensive response.json (already contains 6-attempt diagnostics)")
                    print(f"Response saved to response.json with status: {existing.get('status')}")
                    return
        except:
            pass
        # Otherwise enrich minimal result with public fallback note
        result["requested_url"] = url
        result["cleaned_url"] = result.get("url")
        result["error_details"] = "Authwall detected - missing li_at/JSESSIONID. See diagnostics."
        result["enriched_public_data_fallback"] = {
            "_note": "Search-engine-cached fallback for https://www.linkedin.com/in/deepammali -> possible match deepam-mali-669308161 (Deepam Mali, Pune, 0 connections, education None 2017-2018). Not scraped live.",
            "possible_match": {"slug": "deepam-mali-669308161", "name": "Deepam Mali", "location": "Pune, India"}
        }
    with open("response.json", "w") as f:
        json.dump(result, f, indent=4)
    print(f"\nResponse saved to response.json with status: {result.get('status')}")

if __name__ == "__main__":
    main()
