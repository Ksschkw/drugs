import os
import sys
import time
import random
import re
import json
import csv
import unicodedata
from urllib.parse import urljoin, urlparse
from datetime import datetime
from bs4 import BeautifulSoup
from tqdm import tqdm
from playwright.sync_api import sync_playwright

# ---------- CONFIG just to define the variables first, I'd normally put it in a different file and just import it from there but i figured i'd have to share this code as one file, so ... ----------
BASE_URL = "https://www.drugs.com"
URLS_FILE = "drug_urls.txt"
OUTPUT_JSONL = "drugs_c.jsonl"    # streaming append
OUTPUT_JSON = "drugs_c.json"      # consolidated (rewritten periodically) -- this will rewrite the file every time, so it will be slow since this is a large dataset
OUTPUT_CSV = "drugs_c.csv"        # consolidated CSV (rewritten periodically) -- note: this will rewrite the file every time, so it will be slow since this is a large dataset
PROGRESS_SAVE_INTERVAL = 50       # write JSON/CSV after every N new drugs
HEADLESS = True
MAX_LETTERS = 26                  # 26 => a..z (includes aa..az subpages discovered from index)
REQUEST_TIMEOUT = 60              # seconds
MIN_DELAY = 0.6
MAX_DELAY = 2.0
# -----------------------------

USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 13_5) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.5 Safari/605.1.15",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36",
]

def safe_sleep(a=MIN_DELAY, b=MAX_DELAY):
    time.sleep(random.uniform(a,b))

def clean_text(text: str) -> str:
    if not text:
        return ""
    t = re.sub(r'\s+', ' ', text).strip()
    return t

def normalize_key(name: str) -> str:
    """
    Normalize a section title into a safe column/key name:
    - 'What is X' -> 'definition'
    - remove punctuation incl. '?', '!'
    - collapse whitespace to underscores
    - lowercase
    - prefix with 'k_' if starts with digit
    """
    if not name:
        return ""
    name = name.strip()
    if re.match(r'(?i)^\s*what is\b', name):
        name = "Definition"
    name = unicodedata.normalize("NFKD", name)
    name = name.replace("&", " and ")
    # remove any char that's not letter/digit/underscore/space
    name = re.sub(r"[^\w\s]", "", name, flags=re.UNICODE)
    name = name.lower()
    name = re.sub(r"\s+", "_", name).strip("_")
    if not name:
        name = "unknown"
    if re.match(r"^\d", name):
        name = "k_" + name
    return name

class DrugsScraper:
    def __init__(self, headless=HEADLESS):
        self.base_url = BASE_URL
        self.jsonl_path = OUTPUT_JSONL
        self.json_path = OUTPUT_JSON
        self.csv_path = OUTPUT_CSV
        self.urls_path = URLS_FILE
        self.playwright = None
        self.browser = None
        self.context = None
        self.fieldnames = set(["url", "name"])
        self.drugs = []               # loaded from existing JSONL on start (if any)
        self.processed_urls = set()   # urls already in drugs
        self.new_since_save = 0
        self._setup_playwright(headless=headless)
        # open jsonl for append (create if missing)
        self.jsonl_file = open(self.jsonl_path, "a", encoding="utf-8")
        # preload any existing jsonl for resume
        self._load_existing_jsonl()

    def _setup_playwright(self, headless=True):
        self.playwright = sync_playwright().start()
        ua = random.choice(USER_AGENTS)
        self.browser = self.playwright.chromium.launch(headless=headless)
        self.context = self.browser.new_context(user_agent=ua, viewport={'width':1366,'height':768}, locale='en-US')
        # block images/fonts/stylesheets to speed up and reduce bandwidth
        try:
            def route_handler(route):
                if route.request.resource_type in ("image", "font", "stylesheet"):
                    route.abort()
                else:
                    route.continue_()
            self.context.route("**/*", route_handler)
        except Exception:
            # some environments may not support route; ignore if it fails
            pass

    def close(self):
        try:
            if self.jsonl_file:
                self.jsonl_file.close()
        except Exception:
            pass
        try:
            if self.context:
                self.context.close()
            if self.browser:
                self.browser.close()
            if self.playwright:
                self.playwright.stop()
        except Exception:
            pass

    # ---- HTTP / parsing helper ----
    def get_soup(self, url: str, retries: int = 3):
        for attempt in range(retries):
            try:
                page = self.context.new_page()
                page.goto(url, timeout=REQUEST_TIMEOUT*1000, wait_until='domcontentloaded')
                safe_sleep(0.3, 0.9)
                html = page.content()
                page.close()
                return BeautifulSoup(html, "html.parser")
            except Exception as e:
                tqdm.write(f"[get_soup] attempt {attempt+1} failed for {url}: {e}")
                safe_sleep(1.0 + attempt, 2.0 + attempt)
        tqdm.write(f"[get_soup] giving up on {url}")
        return None

    # ---- index discovery ----
    def get_alpha_index_pages(self, letter: str):
        base = f"{self.base_url}/alpha/{letter}.html"
        soup = self.get_soup(base)
        pages = set([base])
        if not soup:
            # best-effort fallback generation
            for c in "abcdefghijklmnopqrstuvwxyz":
                pages.add(f"{self.base_url}/alpha/{letter}{c}.html")
            pages.add(f"{self.base_url}/alpha/{letter}0-9.html")
            return sorted(pages)
        # find pagination nav with class containing 'ddc-paging' found this from inspection too heh
        pag_nav = soup.find(lambda t: t.name in ('nav','div') and t.get('class') and any('ddc-paging' in c for c in t.get('class')))
        if pag_nav:
            for a in pag_nav.find_all('a', href=True):
                href = a['href']
                if href.startswith('/alpha/') and href.endswith('.html'):
                    pages.add(urljoin(self.base_url, href))
        else:
            for c in "abcdefghijklmnopqrstuvwxyz":
                pages.add(f"{self.base_url}/alpha/{letter}{c}.html")
            pages.add(f"{self.base_url}/alpha/{letter}0-9.html")
        return sorted(pages)

    def get_drug_urls_from_index(self, index_url: str):
        soup = self.get_soup(index_url)
        if not soup:
            return []
        urls = set()
        ul = soup.find('ul', class_=lambda x: x and 'ddc-list-column' in x)
        if ul:
            anchors = ul.find_all('a', href=True)
        else:
            content = soup.find('div', class_=lambda x: x and 'contentBox' in x)
            anchors = content.find_all('a', href=True) if content else soup.find_all('a', href=True)
        for a in anchors:
            href = a.get('href')
            if not href:
                continue
            parsed = urlparse(href)
            if href.startswith('/alpha/') or (parsed.path and parsed.path.startswith('/alpha/')):
                continue
            if href.endswith('.html'):
                full = urljoin(self.base_url, href)
                if urlparse(full).netloc.endswith('drugs.com'):
                    urls.add(full)
        return sorted(urls)

    # ---- page parsing ----
    def find_anchor_nav(self, soup: BeautifulSoup):
        nav = soup.find(lambda tag: tag.name in ('nav','div') and tag.get('class') and any('ddc-anchor-group' in c for c in tag.get('class')))
        if nav:
            return nav
        # fallback: locate any links with class 'ddc-anchor-link', i saw this in my inspection of some pages and noticed the pattern hehe
        links = soup.find_all('a', class_=lambda x: x and 'ddc-anchor-link' in x)
        if links:
            fake = BeautifulSoup("<div></div>", 'html.parser').div
            for a in links:
                fake.append(a)
            return fake
        return None

    def extract_section_by_id(self, soup: BeautifulSoup, section_id: str):
        if not section_id:
            return ""
        section = soup.find(id=section_id)
        if not section:
            alt = section_id.replace('-', '_')
            section = soup.find(id=alt)
        if not section:
            alt = section_id.replace('_', '-')
            section = soup.find(id=alt)
        if not section:
            return ""
        parts = []
        for el in section.find_all(['p','ul','ol','h3','h4','table'], recursive=True):
            if el.name in ('ul','ol'):
                items = []
                for li in el.find_all('li', recursive=False):
                    t = clean_text(li.get_text())
                    if t:
                        items.append(f"- {t}")
                if items:
                    parts.append("\n".join(items))
            elif el.name == 'table':
                rows = []
                for tr in el.find_all('tr'):
                    cells = [clean_text(cell.get_text()) for cell in tr.find_all(['th','td'])]
                    if any(cells):
                        rows.append(" | ".join(cells))
                if rows:
                    parts.append("\n".join(rows))
            elif el.name in ('h3','h4'):
                txt = clean_text(el.get_text())
                if txt:
                    parts.append(f"\n{txt.upper()}\n")
            else:
                txt = clean_text(el.get_text())
                if txt:
                    parts.append(txt)
        return "\n".join(parts).strip()

    def extract_h2_sections(self, soup: BeautifulSoup):
        sections = {}
        h2s = soup.find_all('h2')
        for h2 in h2s:
            name = clean_text(h2.get_text() or "")
            key = normalize_key(name)
            content_parts = []
            for sib in h2.next_siblings:
                if getattr(sib, 'name', None) == 'h2':
                    break
                if getattr(sib, 'name', None) in ('p','ul','ol','table','h3','h4'):
                    if sib.name in ('ul','ol'):
                        items = [clean_text(li.get_text()) for li in sib.find_all('li', recursive=False)]
                        items = [it for it in items if it]
                        if items:
                            content_parts.append("\n".join(["- "+it for it in items]))
                    elif sib.name == 'table':
                        rows = []
                        for tr in sib.find_all('tr'):
                            cells = [clean_text(cell.get_text()) for cell in tr.find_all(['th','td'])]
                            if any(cells): rows.append(" | ".join(cells))
                        if rows: content_parts.append("\n".join(rows))
                    else:
                        txt = clean_text(sib.get_text())
                        if txt:
                            content_parts.append(txt)
            if content_parts:
                sections[key] = "\n".join(content_parts).strip()
        return sections

    def extract_dosage(self, soup: BeautifulSoup, drug_name: str = None) -> str:
        """
        Best-effort extraction of dosage content.
        Steps:
          1) search anchor nav for labels like 'How should I take', 'How to take', 'Dosage', 'Dose'
          2) fallback: search elements containing mg/milligram or dosing keywords and return the best candidate block
        """
        # 1) anchor nav
        try:
            anchor_nav = self.find_anchor_nav(soup)
            if anchor_nav:
                for a in anchor_nav.find_all('a', href=True):
                    txt = clean_text(a.get_text() or "").lower()
                    #idk what i'm doing here, this re is a bit of a mess but it works for the common patterns
                    if re.search(r'\b(dosage|dose|how (should i|to) (take|use)|how should i take|how to take|how do i take|how_should_i_take)\b', txt):
                        href = a['href'].strip()
                        if href.startswith('#'):
                            sec = href[1:]
                            content = self.extract_section_by_id(soup, sec)
                            if content:
                                return content
        except Exception:
            pass

        # 2) fallback heuristic: mg patterns and dosing keywords
        mg_re = re.compile(r'\b\d{1,4}\s*(mg|milligram|milligrams)\b', re.I)
        dose_kw_re = re.compile(r'\b(dosage|dose|take|tablet|capsule|syrup|drop|infant|children|child|adult|per 24 hour|per 24 hours|per day|daily|mg)\b', re.I)

        candidates = []
        # limit the search to likely container tags to reduce noise
        for tag in soup.find_all(['div','section','article','p','ul','ol'], recursive=True):
            text = tag.get_text(separator=' ', strip=True)
            if not text:
                continue
            if mg_re.search(text) or dose_kw_re.search(text):
                # scoring: prefer explicit mg mentions and reasonable length
                score = len(text)
                if mg_re.search(text):
                    score -= 100  # heavily prefer mg-containing nodes (lower score better)
                # penalize extremely long blocks (likely entire page)
                score += max(0, (len(text) - 300) // 50)
                candidates.append((score, tag, text))

        if not candidates:
            return ""

        candidates.sort(key=lambda x: x[0])
        best_tag = candidates[0][1]

        # try to expand to a parent that looks like a real section
        parent = best_tag
        for _ in range(4):
            if parent is None:
                break
            cls = " ".join(parent.get('class') or [])
            # heuristics to stop expanding:
            if parent.name in ('section','article') or 'content' in cls or 'ddc' in cls:
                break
            # if parent contains several paragraphs/list items it's likely the right block
            if parent.name == 'div' and len(parent.find_all(['p','li'])) >= 1:
                break
            parent = parent.parent
        if parent is None:
            parent = best_tag

        # compose cleaned text; prefer paragraph/LI granularity
        lines = []
        for el in parent.find_all(['h3','h4','p','li'], recursive=True):
            t = clean_text(el.get_text())
            if t:
                lines.append(t)
        if not lines:
            result = clean_text(parent.get_text(separator=' ', strip=True))
        else:
            result = "\n".join(lines)

        return result.strip()

    def scrape_drug_page(self, url: str):
        if url in self.processed_urls:
            return None
        soup = self.get_soup(url)
        if not soup:
            return None
        # friendly name
        name = clean_text(url.rstrip('/').split('/')[-1].replace('.html','').replace('-', ' ')).title()
        # try anchors first
        anchor_nav = self.find_anchor_nav(soup)
        sections_map = {}
        if anchor_nav:
            for a in anchor_nav.find_all('a', href=True):
                href = a['href'].strip()
                text = clean_text(a.get_text())
                if not href:
                    continue
                if href.startswith('#'):
                    sec_id = href[1:]
                    key = normalize_key(text or sec_id)
                    content = self.extract_section_by_id(soup, sec_id)
                    if content:
                        sections_map[key] = content
        # fallback to h2 split if nothing found (or to supplement)
        if not sections_map:
            fallback = self.extract_h2_sections(soup)
            if fallback:
                sections_map.update(fallback)
        # build the core record
        drug = {'url': url, 'name': name}
        for k, v in sections_map.items():
            drug[k] = v
            self.fieldnames.add(k)

        # ==== DOSAGE extraction logic: prefer explicit 'how to take' anchor, else heuristic ====
        dosage_text = ""
        # check if there's an existing key in sections_map that indicates 'how to take' or 'dosage'
        possible_keys = [k for k in sections_map.keys() if any(w in k for w in ('how','take','dose','dosage','how_to','how_should'))]
        if possible_keys:
            # pick best key (prefer those that include 'take' or 'dose' explicitly)
            chosen = sorted(possible_keys, key=lambda x: (0 if ('take' in x or 'dose' in x or 'dosage' in x) else 1))[0]
            dosage_text = sections_map.get(chosen, "")

        # if still empty, run heuristic extractor
        if not dosage_text:
            dosage_text = self.extract_dosage(soup, name)

        if dosage_text:
            drug['dosage'] = dosage_text
            self.fieldnames.add('dosage')

        return drug

    # ---- persistence ----
    def _load_existing_jsonl(self):
        if not os.path.exists(self.jsonl_path):
            return
        try:
            count = 0
            with open(self.jsonl_path, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        item = json.loads(line)
                    except Exception:
                        continue
                    self.drugs.append(item)
                    url = item.get('url')
                    if url:
                        self.processed_urls.add(url)
                    for k in item.keys():
                        self.fieldnames.add(k)
                    count += 1
            tqdm.write(f"Loaded {count} existing records from {self.jsonl_path}")
        except Exception as e:
            tqdm.write(f"[load_existing] failed: {e}")

    def save_one_drug(self, drug: dict):
        # append to jsonl
        try:
            self.jsonl_file.write(json.dumps(drug, ensure_ascii=False) + "\n")
            self.jsonl_file.flush()
            try:
                os.fsync(self.jsonl_file.fileno())
            except Exception:
                pass
        except Exception as e:
            tqdm.write(f"[save] failed to append jsonl: {e}")
        # in-memory bookkeeping
        self.drugs.append(drug)
        self.processed_urls.add(drug.get('url'))
        self.new_since_save += 1

        if self.new_since_save >= PROGRESS_SAVE_INTERVAL:
            self._write_consolidated_files()
            self.new_since_save = 0

    def _write_consolidated_files(self):
        # write JSON full
        try:
            with open(self.json_path, "w", encoding="utf-8") as f:
                json.dump(self.drugs, f, ensure_ascii=False, indent=2)
        except Exception as e:
            tqdm.write(f"[save] write JSON failed: {e}")
        # write CSV (rewritten to ensure header consistency)
        try:
            fieldnames = sorted(list(self.fieldnames))
            with open(self.csv_path, "w", newline="", encoding="utf-8") as f:
                writer = csv.DictWriter(f, fieldnames=fieldnames)
                writer.writeheader()
                for item in self.drugs:
                    writer.writerow({k: item.get(k, "") for k in fieldnames})
        except Exception as e:
            tqdm.write(f"[save] write CSV failed: {e}")
        tqdm.write(f"Wrote consolidated JSON ({self.json_path}) and CSV ({self.csv_path}) at {datetime.utcnow().isoformat()}Z")

    # ---- orchestration ----
    def gather_all_drug_urls(self, max_letters=MAX_LETTERS):
        # if urls file exists, resume from it
        if os.path.exists(self.urls_path):
            try:
                with open(self.urls_path, "r", encoding="utf-8") as f:
                    saved = [l.strip() for l in f if l.strip()]
                if saved:
                    tqdm.write(f"Loaded {len(saved)} saved URLs from {self.urls_path}")
                    return saved
            except Exception:
                pass

        letters = "abcdefghijklmnopqrstuvwxyz"[:max_letters]
        all_urls = []
        for letter in tqdm(letters, desc="Letters", unit="letter"):
            idx_pages = self.get_alpha_index_pages(letter)
            tqdm.write(f"Letter {letter.upper()}: {len(idx_pages)} index pages")
            for ip in tqdm(idx_pages, desc=f"Index {letter.upper()}", leave=False):
                try:
                    urls = self.get_drug_urls_from_index(ip)
                    for u in urls:
                        if u not in all_urls:
                            all_urls.append(u)
                    safe_sleep(0.2, 0.8)
                except Exception as e:
                    tqdm.write(f"Error extracting urls from {ip}: {e}")
        # write to file for resume
        try:
            with open(self.urls_path, "w", encoding="utf-8") as f:
                for u in all_urls:
                    f.write(u + "\n")
            tqdm.write(f"Saved {len(all_urls)} URLs to {self.urls_path}")
        except Exception as e:
            tqdm.write(f"[gather] could not save urls file: {e}")
        return all_urls

    def scrape_list(self, urls, start_index=0, max_drugs=None):
        if max_drugs:
            urls = urls[start_index:start_index+max_drugs]
        total = len(urls)
        tqdm.write(f"Starting scraping {total} drugs (skipping already-processed).")
        for url in tqdm(urls, desc="Scraping drugs", unit="drug"):
            try:
                if url in self.processed_urls:
                    # skip quickly
                    continue
                drug = self.scrape_drug_page(url)
                if drug:
                    self.save_one_drug(drug)
                    tqdm.write(f"Saved: {drug.get('name')} ({drug.get('url')})")
                else:
                    tqdm.write(f"Skipped/failed: {url}")
            except Exception as e:
                tqdm.write(f"[scrape_list] error scraping {url}: {e}")
            safe_sleep(MIN_DELAY, MAX_DELAY)
        # final save
        if self.new_since_save > 0:
            self._write_consolidated_files()
            self.new_since_save = 0
        tqdm.write("Scrape completed.")

# ---- main runner ----
def main():
    scraper = DrugsScraper(headless=HEADLESS)
    try:
        urls = scraper.gather_all_drug_urls(max_letters=MAX_LETTERS)
        # By default this will scrape all gathered URLs; you can edit that max_drugs that i put at the top to limit
        scraper.scrape_list(urls, max_drugs=None)
    except KeyboardInterrupt:
        tqdm.write("Interrupted by user — saving progress and exiting.")
    finally:
        scraper.close()
        tqdm.write("Done. Files: " + ", ".join([OUTPUT_JSONL, OUTPUT_JSON, OUTPUT_CSV, URLS_FILE]))

if __name__ == "__main__":
    main()