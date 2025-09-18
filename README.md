# Comprehensive Guide to Scraping Drugs.com

## Overview

This script is a robust web scraper for extracting drug information from Drugs.com. It evolved from simple requests to a browser automation approach to handle anti-scraping measures.

## Why the Evolution Was Necessary

### Initial Approach: Requests + BeautifulSoup
1. **Simple requests** were getting blocked by the website
2. **HTTP errors** (403, 429) indicated anti-scraping protection
3. **Missing content** - some content loaded dynamically wasn't captured

### Solution: Playwright
1. **Simulates real browser** behavior
2. **Handles JavaScript-rendered** content
3. **Bypasses basic** anti-scraping measures
4. **More realistic** user interaction patterns

## Website Inspection Process

### Key Discoveries:
1. **Pagination structure**: Found `ddc-paging` class for index pages
2. **Navigation anchors**: Discovered `ddc-anchor-group` and `ddc-anchor-link` classes
3. **Content organization**: Identified `ddc-list-column` for drug lists
4. **URL patterns**: Noticed `/alpha/{letter}.html` pattern for alphabetical indexing

## Code Breakdown

### 1. Configuration
```python
BASE_URL = "https://www.drugs.com"
URLS_FILE = "drug_urls.txt"
OUTPUT_JSONL = "drugs_c.jsonl"
# ... other config
```
- **Multiple output formats** for flexibility
- **Progress saving** to prevent data loss
- **Random delays** to avoid detection

### 2. Browser Simulation Setup
```python
def _setup_playwright(self, headless=True):
    self.playwright = sync_playwright().start()
    ua = random.choice(USER_AGENTS)
    self.browser = self.playwright.chromium.launch(headless=headless)
    self.context = self.browser.new_context(
        user_agent=ua, 
        viewport={'width':1366,'height':768},
        locale='en-US'
    )
```
- **Random user agents** to appear as different browsers
- **Realistic viewport** size
- **Resource blocking** for faster loading

### 3. URL Discovery
```python
def get_alpha_index_pages(self, letter: str):
    base = f"{self.base_url}/alpha/{letter}.html"
    # Finds pagination in nav with 'ddc-paging' class
```
- **Discovers all index pages** for each letter
- **Handles sub-pages** (aa, ab, ac, etc.)
- **Fallback generation** if parsing fails

### 4. Content Extraction
```python
def extract_section_by_id(self, soup: BeautifulSoup, section_id: str):
    # Extracts content from specific sections
```
- **Multiple fallback strategies** for different page layouts
- **Comprehensive text cleaning** and normalization
- **Structured data extraction** from tables and lists

### 5. Special Handling for Dosage Information
```python
def extract_dosage(self, soup: BeautifulSoup, drug_name: str = None) -> str:
    # Specialized extraction for dosage information
```
- **Anchor navigation** for direct access to dosage sections
- **Heuristic matching** for dosage-related content
- **Pattern recognition** for mg/milligram mentions

### 6. Robust Error Handling
```python
def get_soup(self, url: str, retries: int = 3):
    for attempt in range(retries):
        try:
            # Attempt to get page content
        except Exception as e:
            # Retry with increasing delays
```
- **Multiple retries** for failed requests
- **Exponential backoff** for retry delays
- **Graceful degradation** when elements aren't found

### 7. Data Management
```python
def save_one_drug(self, drug: dict):
    # Appends to JSONL file immediately
    # Periodically writes consolidated formats
```
- **Streaming output** to JSONL for immediate saving
- **Periodic consolidation** to JSON/CSV
- **Field tracking** for consistent CSV headers

## Key Techniques for Efficient Scraping

1. **Selective Resource Loading**:
   - Block images, fonts, and stylesheets
   - Faster page loading without unnecessary resources

2. **Intelligent Delays**:
   - Random delays between requests
   - Respectful scraping to avoid overwhelming servers

3. **Content-Aware Extraction**:
   - Multiple fallback strategies for different page layouts
   - Pattern recognition for important content

4. **Resume Capability**:
   - Saves progress periodically
   - Can restart from last position

5. **Adaptive Parsing**:
   - Handles different page structures
   - Extracts both structured and unstructured content

## Usage Instructions

1. **Install dependencies**:
   ```bash
   pip install playwright beautifulsoup4 tqdm
   playwright install chromium
   ```

2. **Run the scraper**:
   ```bash
   python scraper.py
   ```

3. **Output files**:
   - `drug_urls.txt`: All discovered drug URLs
   - `drugs_c.jsonl`: Streamed raw data (append-only)
   - `drugs_c.json`: Consolidated JSON data
   - `drugs_c.csv`: Consolidated CSV data

## Anti-Detection Measures

1. **Realistic browser fingerprints**
2. **Randomized delay patterns**
3. **User agent rotation**
4. **Natural mouse movements** (via Playwright)
5. **Human-like interaction timing**

## Legal and Ethical Considerations

1. **Respect robots.txt** (check before scraping)
2. **Add significant delays** between requests
3. **Cache responses** to avoid re-scraping
4. **Attribute data properly** if used publicly
5. **Check Terms of Service** for scraping restrictions

This approach represents a professional, respectful web scraping methodology that prioritizes website health while extracting comprehensive data through adaptive techniques.