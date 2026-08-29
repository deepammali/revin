# LinkedIn Scraper - Credential-Based Authentication Implementation Plan

## Overview
Add a complete authentication system using email/password from `.env`, headless Playwright login flow, session persistence via `storage_state.json`, and extremely detailed structured logging.

**Key Requirements:**
- Credentials from `.env` file (python-dotenv)
- Headless Playwright login (no 2FA needed)
- One profile per run
- Detailed structured logging (structlog)
- Anti-ban measures without proxy
- Session persistence via storage_state.json

---

## Dependencies
```bash
pip install python-dotenv structlog
```

---

## File Structure

```
scraper/
├── auth/
│   ├── __init__.py           # Public API: LinkedInAuth, AuthConfig, SessionManager
│   ├── credentials.py        # Credential loading from .env
│   ├── login_flow.py         # Headless login automation
│   ├── session.py            # Storage state persistence
│   └── challenges.py         # Challenge detection (captcha, checkpoint)
├── logging_config.py         # Structured logging setup (structlog)
├── config.py                 # Extended with AuthConfig
├── human_behavior.py         # Anti-ban: human-like interactions
├── rate_limiter.py           # Enhanced with daily/hourly limits
├── scraper.py                # Updated to use SessionManager
└── __init__.py               # Export new auth module

main.py                       # CLI: login, scrape subcommands
.env.example                  # Template for credentials
```

---

## Component Design

### 1. `scraper/logging_config.py` - Structured Logging
**Library:** `structlog` with JSON output option

**Log Events to Capture:**

| Event | Context Fields |
|-------|----------------|
| `login_started` | email (masked), headless, url |
| `login_page_loaded` | url, title, load_time_ms |
| `credentials_filled` | email_masked, field_selectors_used |
| `login_submitted` | button_selector, wait_time_ms |
| `2fa_prompt_detected` | type, challenge_url |
| `login_success` | final_url, cookies_count, storage_state_saved |
| `login_failed` | error, failure_stage, page_title, url |
| `session_loaded` | storage_state_path, cookies_count |
| `session_validated` | valid, check_url, response_time_ms |
| `session_expired` | reason, action_taken |
| `scrape_started` | url, profile_slug |
| `page_navigated` | url, wait_selector, load_time_ms |
| `selector_tried` | selector_type, selector, success, attempt |
| `extraction_completed` | section, fields_found, duration_ms |
| `rate_limit_wait` | delay_seconds, reason |
| `challenge_detected` | type, url, action |
| `error` | exception_type, message, traceback |

**Configuration:**
- Console output: colored, human-readable (default)
- File output: JSON lines (optional, for log aggregation)
- Level: DEBUG for maximum detail

---

### 2. `scraper/auth/credentials.py` - Credential Management
```python
@dataclass
class Credentials:
    email: str
    password: str
    totp_secret: Optional[str] = None
    
    @classmethod
    def from_env(cls, env_path: str = ".env") -> "Credentials":
        # Load from .env using python-dotenv
        # Validate required fields
        # Return Credentials instance
    
    def mask_email(self) -> str:
        # Return masked version for logging: ab***@domain.com
```

**Security:**
- Never log full credentials
- Mask email in all log output
- Support optional TOTP secret (for future 2FA)

---

### 3. `scraper/auth/login_flow.py` - Headless Login Automation
**Class:** `LinkedInLogin`

**Flow:**
1. Navigate to `https://www.linkedin.com/login`
2. Wait for page load, log timing
3. Fill email field with human-like typing (variable delays)
4. Fill password field with human-like typing
5. Check "Remember me" checkbox
6. Click submit button
7. Wait for navigation to feed/profile
8. Detect and handle challenges:
   - Checkpoint (device recognition): click "This was me"
   - CAPTCHA: log error, fail gracefully (headless cannot solve)
   - Rate limit: log, fail
9. On success: return True

**Selectors (configurable via AuthConfig):**
- Email: `#username`
- Password: `#password`
- Submit: `button[type="submit"]`
- Remember me: `input[name="rememberMeOptIn"]`

**Logging:** Every step logged with timing, selectors used, success/failure

---

### 4. `scraper/auth/session.py` - Session Persistence
**Class:** `SessionManager`

**Methods:**
- `get_context(browser) -> BrowserContext`: Load existing session or create new via login
- `_validate_context(context) -> bool`: Lightweight check - navigate to feed, verify logged in
- `_save_session(context)`: Save `storage_state.json` (cookies + localStorage + sessionStorage)

**Logic:**
1. Check if `storage_state.json` exists
2. If yes: create context with storage_state, validate
3. If valid: return context
4. If invalid/missing: run login flow, save new storage_state, return context

---

### 5. `scraper/auth/challenges.py` - Challenge Detection
**Dataclass:** `Challenge` with `type`, `url`, `details`

**Detection Patterns:**
```python
CHALLENGE_PATTERNS = {
    "captcha": ["captcha", "recaptcha", "hcaptcha", "challenge", "verify you are human"],
    "checkpoint": ["checkpoint", "verify your identity", "security check", "recognize this device", "unusual activity"],
    "rate_limit": ["too many requests", "rate limit", "try again later", "999"],
    "suspicious_activity": ["suspicious activity", "verify your account", "unusual login"],
}
```

**Detection:** Check URL, title, and page content against patterns

---

### 6. `scraper/human_behavior.py` - Anti-Ban Behavior Simulation
**Functions:**
- `human_type(page, selector, text)`: Variable keystroke delays (50-200ms), occasional pauses
- `human_click(page, selector)`: Move mouse to element, then click
- `human_scroll(page)`: Variable scroll speed, pauses, occasional up-scroll
- `random_page_interaction(page)`: Random mouse movement, hover

**Purpose:** Make automation indistinguishable from human browsing

---

### 7. `scraper/config.py` - Extended with AuthConfig
```python
@dataclass
class AuthConfig:
    # Session
    storage_state_path: str = "storage_state.json"
    cookie_file: str = "cookies.json"
    auto_save_session: bool = True
    
    # Login
    headless: bool = True
    login_timeout: int = 60000
    max_login_retries: int = 3
    
    # Selectors (overrideable)
    email_selector: str = "#username"
    password_selector: str = "#password"
    submit_selector: str = 'button[type="submit"]'
    remember_me_selector: str = 'input[name="rememberMeOptIn"]'
    
    # Rate limits (per session)
    daily_limit: int = 50
    hourly_limit: int = 10
    min_delay_seconds: float = 5.0
    max_delay_seconds: float = 15.0
```

---

### 8. `scraper/rate_limiter.py` - Enhanced Rate Limiting
**Features:**
- Daily limit: 50 requests
- Hourly limit: 10 requests
- Per-request delay: 5-15 seconds (randomized)
- Thread-safe with Lock
- Tracks requests per day/hour with automatic reset
- Raises `RateLimitExceeded` exception when limits hit

---

### 9. `scraper/scraper.py` - Updated Integration
**Changes:**
- Accept `auth_config` and `credentials` parameters
- Use `SessionManager` to get authenticated context
- Apply human behavior before extraction
- Detailed logging at every step
- Handle `RateLimitExceeded` and `AuthenticationError` exceptions
- Log extraction results per section

---

### 10. `main.py` - CLI with Subcommands
```bash
# Login and save session
python main.py login --env .env --log-level DEBUG

# Scrape profile (uses saved session, auto-refreshes if expired)
python main.py scrape "https://www.linkedin.com/in/username/" --env .env --log-level DEBUG --json-logs

# Force re-login
python main.py scrape "https://www.linkedin.com/in/username/" --force-login
```

**Arguments:**
- `login`: Authenticate and save storage_state.json
- `scrape`: Scrape a profile URL
- `--env`: Path to .env file (default: .env)
- `--log-level`: DEBUG, INFO, WARNING, ERROR
- `--json-logs`: Output JSON structured logs
- `--force-login`: Ignore existing session, re-authenticate

---

### 11. `.env.example`
```bash
# LinkedIn Credentials (required)
LINKEDIN_EMAIL=your_email@example.com
LINKEDIN_PASSWORD=your_password

# Optional: TOTP secret for 2FA (base32 encoded)
# LINKEDIN_TOTP_SECRET=JBSWY3DPEHPK3PXP
```

---

## Anti-Ban Measures (No Proxy, No 2FA)

| Layer | Implementation |
|-------|----------------|
| **Fingerprint** | Rotate realistic Chrome fingerprints (Win/Mac/Linux) per session via BrowserConfig |
| **Behavior** | `human_behavior.py`: variable typing, natural scroll, mouse movement, random interactions |
| **Timing** | RateLimiter: 5-15s between requests, 10/hr, 50/day hard limits |
| **Session** | Full `storage_state` (cookies + localStorage + sessionStorage) not just cookies |
| **Challenges** | Detect captcha/checkpoint → log details → fail gracefully |
| **Headers** | Realistic UA, Accept-Language, Sec-CH-UA headers via BrowserConfig |
| **Navigation** | Always visit feed first → then profile (establishes session context) |
| **Login** | Headless but with human-like typing delays, remember-me checked |

---

## Implementation Order

1. `logging_config.py` + integrate into `scraper/__init__.py`
2. `auth/credentials.py` + `.env.example`
3. `auth/challenges.py` 
4. `auth/login_flow.py`
5. `auth/session.py`
6. `auth/__init__.py`
7. `human_behavior.py`
8. Update `config.py` with `AuthConfig`
9. Update `rate_limiter.py` with daily/hourly limits
10. Update `scraper.py` to use `SessionManager`
11. Update `main.py` with `login` / `scrape` subcommands
12. Tests for auth module

---

## Testing Strategy

- Unit tests for: credential loading, challenge detection, rate limiter
- Integration test: mock Playwright page for login flow
- HTML fixtures for challenge pages (captcha, checkpoint)
- Test session load/validate/save cycle

---

## Approval Required

**Please review and confirm:**
1. `.env` location: Project root (`/home/owl-ai/revin/.env`) ✓
2. Log output: Console (colored) + optional file (JSON) ✓
3. Login timeout: 60s ✓
4. Session storage: Single `storage_state.json` ✓
5. Failure handling: Fail fast with detailed logs, no auto-retry on auth failure ✓
6. Headless login: Confirmed True ✓
4. Credentials validation: Fail fast if .env missing ✓
5. Scale: One profile per run ✓

**Reply "approved" to proceed with implementation.**