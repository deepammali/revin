import argparse
import json
import sys

from scraper.config import ScraperConfig
from scraper.logging_config import setup_logging, get_logger
from scraper.scraper_v2 import HybridLinkedInScraper

from revapi.db import make_storage


def main():
    parser = argparse.ArgumentParser(
        description="LinkedIn Profile Scraper",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Scrape a profile using cookies + storage_state.json
  python main.py scrape https://www.linkedin.com/in/username/

  # List stored profiles
  python main.py list

  # Get a profile from storage
  python main.py get deepammali

  # Search profiles
  python main.py search --company "Google"
        """,
    )
    parser.add_argument(
        "--log-level",
        default="INFO",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        help="Log level (default: INFO)",
    )
    parser.add_argument(
        "--json-logs",
        action="store_true",
        help="Output logs as JSON",
    )

    subparsers = parser.add_subparsers(dest="command", help="Command to run")

    scrape_parser = subparsers.add_parser("scrape", help="Scrape a LinkedIn profile")
    scrape_parser.add_argument("url", help="LinkedIn profile URL")
    scrape_parser.add_argument(
        "--cookies",
        default="cookies.json",
        help="Path to cookies file (default: cookies.json)",
    )

    list_parser = subparsers.add_parser("list", help="List stored profiles")
    list_parser.add_argument(
        "--limit",
        type=int,
        default=20,
        help="Max profiles to show (default: 20)",
    )

    get_parser = subparsers.add_parser("get", help="Get a stored profile")
    get_parser.add_argument("slug", help="Profile slug or URL")

    search_parser = subparsers.add_parser("search", help="Search profiles")
    search_parser.add_argument("--name", help="Search by name")
    search_parser.add_argument("--company", help="Search by company")
    search_parser.add_argument("--location", help="Search by location")
    search_parser.add_argument("--skill", help="Search by skill")
    search_parser.add_argument(
        "--limit", type=int, default=20, help="Max results (default: 20)"
    )

    history_parser = subparsers.add_parser("history", help="Show scrape history")
    history_parser.add_argument(
        "--slug", help="Filter by profile slug"
    )
    history_parser.add_argument(
        "--limit", type=int, default=20, help="Max entries (default: 20)"
    )

    stats_parser = subparsers.add_parser("stats", help="Show storage statistics")

    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        sys.exit(1)

    setup_logging(level=args.log_level, json_output=args.json_logs)
    logger = get_logger("main")

    if args.command == "scrape":
        run_scrape(args, logger)
    elif args.command == "list":
        run_list(args, logger)
    elif args.command == "get":
        run_get(args, logger)
    elif args.command == "search":
        run_search(args, logger)
    elif args.command == "history":
        run_history(args, logger)
    elif args.command == "stats":
        run_stats(args, logger)


def run_scrape(args, logger):
    config = ScraperConfig()
    config.auth.cookie_file = args.cookies

    storage = make_storage("sqlite:///data/profiles.db")
    scraper = HybridLinkedInScraper(
        cookie_file=args.cookies,
        config=config,
        storage=storage,
    )

    logger.info("scrape_started", url=args.url)
    result = scraper.scrape_profile(args.url)

    if result.success and result.profile:
        output = result.profile.to_dict()
        print(json.dumps(output, indent=2, ensure_ascii=False))

        with open("response.json", "w") as f:
            json.dump(output, f, indent=2, ensure_ascii=False)
        logger.info(
            "response_saved",
            path="response.json",
            status=result.profile.metadata.status,
        )
    else:
        output = {
            "url": args.url,
            "status": "failed",
            "error": result.error,
            "failure_reason": result.failure_reason,
            "diagnostics": result.diagnostics,
        }
        print(json.dumps(output, indent=2, ensure_ascii=False))

        with open("response.json", "w") as f:
            json.dump(output, f, indent=2, ensure_ascii=False)
        logger.error("scrape_failed", error=result.error, reason=result.failure_reason)
        sys.exit(1)


def run_list(args, logger):
    storage = make_storage("sqlite:///data/profiles.db")
    profiles = storage.list_profiles(limit=args.limit)

    if not profiles:
        print("No profiles stored.")
        return

    print(f"\nStored profiles ({len(profiles)}):\n")
    for p in profiles:
        print(f"  [{p.id}] {p.name or 'Unknown'} - {p.slug}")
        print(f"       {p.headline or 'No headline'}")
        print(f"       {p.location or 'No location'} | {p.status} | {p.scraped_at}")
        print()


def run_get(args, logger):
    storage = make_storage("sqlite:///data/profiles.db")

    slug = args.slug
    if "linkedin.com/in/" in slug:
        slug = slug.rstrip("/").split("/")[-1]

    profile = storage.get_profile(vanity=slug)
    if not profile:
        print(f"Profile not found: {args.slug}")
        sys.exit(1)

    print(json.dumps(profile.to_dict(), indent=2, ensure_ascii=False))


def run_search(args, logger):
    storage = make_storage("sqlite:///data/profiles.db")
    profiles = storage.search_profiles(
        name=args.name,
        company=args.company,
        location=args.location,
        skill=args.skill,
        limit=args.limit,
    )

    if not profiles:
        print("No matching profiles found.")
        return

    print(f"\nSearch results ({len(profiles)}):\n")
    for p in profiles:
        print(f"  [{p.id}] {p.name or 'Unknown'} - {p.slug}")
        print(f"       {p.headline or 'No headline'}")
        print(f"       {p.location or 'No location'} | {p.status}")
        print()


def run_history(args, logger):
    storage = make_storage("sqlite:///data/profiles.db")
    vanity = None
    if args.slug:
        profile = storage.get_profile(vanity=args.slug)
        if profile:
            vanity = profile.vanity

    history = storage.get_scrape_history(vanity=vanity, limit=args.limit)

    if not history:
        print("No scrape history found.")
        return

    print(f"\nScrape history ({len(history)}):\n")
    for h in history:
        status_icon = "ok" if h["status"] == "complete" else "!!"
        print(f"  [{status_icon}] {h['profile_url']}")
        print(f"       Status: {h['status']} | {h['scraped_at']}")
        if h.get("error"):
            print(f"       Error: {h['error']}")
        print()


def run_stats(args, logger):
    storage = make_storage("sqlite:///data/profiles.db")
    stats = storage.get_stats()

    print("\nStorage Statistics:")
    print(f"  Total profiles:    {stats['total_profiles']}")
    print(f"  Successful:        {stats['successful']}")
    print(f"  Failed:            {stats['failed']}")
    print(f"  Partial:           {stats['partial']}")
    print(f"  Total scrapes:     {stats['total_scrapes']}")
    print()


if __name__ == "__main__":
    main()
