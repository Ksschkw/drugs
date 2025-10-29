# Comprehensive Guide to Scraping Drugs.com and Building a RAG System with if(If ya like)

## Table of Contents
1. [Overview](#overview)
2. [Why the Evolution Was Necessary](#why-the-evolution-was-necessary)
   - [Initial Approach: Requests + BeautifulSoup](#initial-approach-requests--beautifulsoup)
   - [Solution: Playwright](#solution-playwright)
3. [Website Inspection Process](#website-inspection-process)
4. [Code Breakdown](#code-breakdown)
   - [Configuration](#1-configuration)
   - [Browser Simulation Setup](#2-browser-simulation-setup)
   - [URL Discovery](#3-url-discovery)
   - [Content Extraction](#4-content-extraction)
   - [Special Handling for Dosage Information](#5-special-handling-for-dosage-information)
   - [Robust Error Handling](#6-robust-error-handling)
   - [Data Management](#7-data-management)
5. [Key Techniques for Efficient Scraping](#key-techniques-for-efficient-scraping)
6. [Complete Pipeline: From Scraping to RAG](#complete-pipeline-from-scraping-to-rag)
   - [Installation and Setup](#step-1-installation-and-setup)
   - [Run the Scraper](#step-2-run-the-scraper)
   - [Transform to RAG System](#step-3-transform-to-rag-system)
   - [Access Your Medical Knowledge Base](#step-4-access-your-medical-knowledge-base)
7. [OpenRouter API Key Setup](#openrouter-api-key-setup)
8. [Example Queries for Your RAG System](#example-queries-for-your-rag-system)
9. [Anti-Detection Measures](#anti-detection-measures)
10. [Legal and Ethical Considerations](#legal-and-ethical-considerations)
11. [Benefits of the Complete Pipeline](#benefits-of-the-complete-pipeline)

## Overview

This guide covers a complete pipeline from scraping drug information from Drugs.com to transforming it into a queryable Retrieval-Augmented Generation (RAG) system. The solution evolved from simple requests to browser automation to handle anti-scraping measures, and culminates in creating an intelligent medical knowledge base.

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

## Complete Pipeline: From Scraping to RAG

### Step 1: Installation and Setup

**Install Python dependencies for scraping**:
```bash
pip install playwright beautifulsoup4 tqdm
playwright install chromium
```

**Install kssrag only if you want the RAG system**:
```bash
pip install kssrag
```

### Step 2: Run the Scraper

```bash
python drugs_scraper.py
```

This will create:
- `drug_urls.txt`: All discovered drug URLs
- `drugs_c.jsonl`: Streamed raw data (append-only)
- `drugs_c.json`: Consolidated JSON data
- `drugs_c.csv`: Consolidated CSV data

### Step 3: Transform to RAG System

**Important: You need an OpenRouter API key for the RAG system**

```bash
python -m kssrag.cli server \
  --file drugs_c.json \
  --format json \
  --vector-store hybrid_online \
  --port 8000 \
  --system-prompt "You are a knowledgeable medical assistant specialized in pharmaceutical information. Provide accurate information about drugs, their uses, dosages, and side effects based on the Drugs.com database."
```

### Step 4: Access Your Medical Knowledge Base

Once the server is running:
1. Visit `http://localhost:8000/docs` for Swagger UI documentation
2. Visit `http://localhost:8000/openapi` for the OpenAPI schema
3. Start querying your pharmaceutical knowledge base

## OpenRouter API Key Setup

**Required for RAG functionality only:**

1. **Get your API key**:
   - Visit [OpenRouter](https://openrouter.ai/) to create an account
   - Generate an API key in your dashboard

2. **Create a .env file** in your project directory:
   ```bash
   echo "OPENROUTER_API_KEY=your_actual_api_key_here" > .env
   ```

3. **File structure**:
   ```
   your-project/
   ├── drugs_scraper.py
   ├── .env          # <-- Add this file with your API key
   ├── drugs_c.json  # <-- Created by the scraper
   └── (other files)
   ```

4. **Alternative: Export as environment variable**:
   ```bash
   export OPENROUTER_API_KEY="your_actual_api_key_here"
   ```

**Note**: The scraping process does NOT require an OpenRouter API key. Only the RAG system needs it for LLM interactions.

## Example Queries for Your RAG System

- "What are the side effects of ibuprofen?"
- "What is the recommended dosage for amoxicillin for children?"
- "Compare the interactions between aspirin and warfarin"
- "What precautions should I take with metformin?"
- "List the common brand names for sertraline"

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
6. **Include disclaimer** that this is for educational purposes only
7. **Be aware of API costs** when using OpenRouter for the RAG system

## Benefits of the Complete Pipeline

1. **End-to-end solution**: From data collection to intelligent query system
2. **Scalable**: Handles large pharmaceutical datasets
3. **Queryable**: Transform raw data into an interactive knowledge base
4. **API access**: RESTful interface for integration with other applications
5. **Hybrid search**: Combines semantic understanding with keyword matching
6. **Modular**: Scraping and RAG are separate - use only what you need

This comprehensive approach represents a professional, respectful web scraping methodology that prioritizes website health while extracting comprehensive data, and transforms it into a valuable medical knowledge resource through advanced RAG technology.
HEHE
