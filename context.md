# Reverse Engineer a LinkedIn Profile URL to extract all possible details.

    *   *Input:* A LinkedIn Profile URL (e.g., `https://www.linkedin.com/in/username/`).
    *   *Output:* A structured object/dictionary containing all details (Name, Headline, Experience, Education, Skills, etc.).
    *   *Challenges:*
    *   *   Dynamic content (JavaScript rendering).
    *   *   Infinite scroll/Lazy loading (for experience/skills).
    *   *   Different types of profiles (Person, Company, School).
    *   *   Rate limiting and Bot detection.

    *   *Step 1: URL Parsing.* Extract the unique ID or slug from the URL.
    *   *Step 2: Navigation.* Go to the URL.
    *   *Step 3: Wait for Load.* Ensure the main "About" and "Experience" sections are visible.
    *   *Step 4: Extraction.* Map specific CSS selectors to data fields.
    *   *Step 5: Handling "See More".* Expand sections like "About" and "Experience" to get full text.

    *   *Phase 1: Setup.* Define the input and the output structure.
    *   *Phase 2: The Scraper Engine.* Choose the tool (Playwright is recommended for LinkedIn).
    *   *Phase 3: The Extraction Logic.* Break down the profile into components (Header, About, Experience, Education, Skills, Honors, etc.).
    *   *Phase 4: Refinement.* Handle pagination/scrolling for long lists.

---

### The Architectural Plan:

**1. Input Normalization**
*   The system must accept a standard LinkedIn URL (e.g., `https://www.linkedin.com/in/username/`).
*   **Instruction:** Extract the unique "slug" (the part after `/in/`) to handle different URL formats (like those with `?utm_source` parameters).

**2. The Engine Selection (Recommendation: Playwright)**
*   LinkedIn is a heavy JavaScript application. I recommend using **Playwright** over BeautifulSoup because it handles "Lazy Loading" (content that appears as you scroll) and "See More" buttons much better.

**3. The Extraction Strategy (The "Component" Approach)**
Instead of grabbing the whole page at once, we will break the profile into logical components to ensure no data is missed:
*   **Header:** Name, Headline, Current Position, Location, Profile Picture.
*   **About:** The summary text (handle the "See more" expansion).
*   **Experience:** A list of objects containing: *Title, Company, Duration, Description, and Bullet Points.*
*   **Education:** A list of objects containing: *School, Degree, Field of Study, and Dates.*
*   **Skills:** A list of skills with proficiency levels (if available).
*   **Honors & Awards / Certifications:** Secondary lists.

**4. Handling Dynamic Content**
*   **The "See More" Problem:** Many sections (like Experience) truncate text. The code must click the "See more" button for each entry to capture the full description.
*   **Scrolling:** For long profiles, we need to trigger a scroll to the bottom of the "Experience" and "Education" sections to ensure all items are rendered in the DOM.

**5. Data Structure**
*   The final output should be a structured **JSON object**. This makes it easy to pass to a frontend or a database.

---

### Phase 1: The Foundation
**Goal:** Initialize the browser, handle the session, and extract the "Header" information (Name, Headline, Location).

---

### Instructions:

#### 1. Environment Setup
*   Install `playwright` and `playwright-python`.
*   Install `pytest` (optional, but recommended for testing individual components).
*   Initialize a project structure:
    *   `main.py` (Entry point)
    *   `scraper.py` (The main class)
    *   `cookies.json` (To store our session)

#### 2. Cookie Preparation (Manual Step)
*   Ask the user to log into LinkedIn in a browser.
*   Use a browser extension (like "EditThisCookie") or the Playwright `context.storage_state()` method to export the cookies into a `cookies.json` file.
*   *Note: This avoids the need to write complex logic for "Username/Password" fields and Captchas every time the script runs.*

#### 3. The `LinkedInScraper` Class
Create a class `LinkedInScraper` with the following requirements:

**A. Constructor (`__init__`):**
*   Accept a `cookie_file` path as an argument.
*   Initialize a Playwright `sync_browser` instance.
*   Create a `browser_context` that loads the cookies from the `cookies.json` file.
*   Create a `page` object from that context.

**B. URL Normalization Method (`_clean_url`):**
*   Input: A raw URL (e.g., `https://www.linkedin.com/in/william-gates/?utm_source=share`).
*   Action: Use Regex to extract the "slug" (the part between `/in/` and the next `/` or `?`).
*   Output: A clean URL (e.g., `https://www.linkedin.com/in/william-gates/`).

**C. The Main Scrape Method (`scrape_profile`):**
*   Input: The cleaned URL.
*   Action: 
    1. Navigate to the URL.
    2. Wait for the selector `.pv-text-bold` (or the main name selector) to be visible.
    3. Call the sub-methods for each section.
    4. Return a dictionary containing all extracted data.

**D. The Header Extraction Method (`_extract_header`):**
*   Extract the following using CSS Selectors:
    *   **Name:** `.text-attention` or `h1.text-attention`
    *   **Headline:** `.text-body-medium` (usually the first one after the name)
    *   **Location:** `.text-body-medium` (the one following the headline)
*   Return these as a sub-dictionary.

#### 4. Execution Flow
*   In `main.py`, create a simple script that:
    1. Takes a URL from the user.
    2. Instantiates the `LinkedInScraper`.
    3. Prints the resulting JSON dictionary to the console.

---

### Testing Plan
**Goal:** Verify all extraction methods work correctly with test input.

**Test Input:** `https://www.linkedin.com/in/deepammali`

**Test Cases:**
1. **URL Cleaning:** Verify `_clean_url` extracts the correct slug
2. **Header Extraction:** Verify name, headline, and location are extracted
3. **About Section:** Verify "See More" expansion works
4. **Experience:** Verify all experience items are captured
5. **Education:** Verify all education items are captured
6. **Skills:** Verify all skills are captured
7. **Recommendations:** Verify recommendations are captured
8. **Projects:** Verify projects are captured
9. **Honors:** Verify honors are captured
10. **Contact Info:** Verify contact methods are captured
11. **Profile Picture:** Verify image URL and dimensions are captured

**Expected Output:** A `response.json` file containing all extracted data.

---

### Phase 2: The Scraper Engine
**Goal:** Core scraping functionality with proper error handling.

---

### Phase 3: Component-Based Extraction
**Goal:** Break down the profile into logical components.

---

### Phase 4: Refinement
**Goal:** Handle pagination, scrolling, and dynamic content.

---

### Test Results
**Test Input:** `https://www.linkedin.com/in/deepammali`

**Status:** In Progress

**Components Tested:**
- [ ] URL Cleaning
- [ ] Header Extraction
- [ ] About Section
- [ ] Experience
- [ ] Education
- [ ] Skills
- [ ] Recommendations
- [ ] Projects
- [ ] Honors
- [ ] Contact Info
- [ ] Profile Picture

**Output File:** `response.json`
