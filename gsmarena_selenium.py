"""
GSMArena Web Scraper - Selenium Version
Uses a real browser to avoid rate limiting and appear more like a human user.
"""

from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from selenium.common.exceptions import TimeoutException, NoSuchElementException
import pandas as pd
import json
import time
import random
import re
import os
import argparse
from datetime import datetime

# Configuration
BASE_URL = "https://www.gsmarena.com/"

# Rate limiting - behave like a human
MIN_DELAY = 5  # Minimum seconds between requests
MAX_DELAY = 12  # Maximum seconds between requests
AUTO_SAVE_INTERVAL = 5  # Save progress every N phones

# All brands on GSMArena
BRANDS = {
    "samsung": 9, "apple": 48, "huawei": 58, "nokia": 1, "sony": 7,
    "lg": 20, "htc": 45, "motorola": 4, "lenovo": 73, "xiaomi": 80,
    "google": 107, "honor": 121, "oppo": 82, "realme": 118, "oneplus": 95,
    "nothing": 128, "vivo": 98, "meizu": 74, "asus": 46, "alcatel": 5,
    "zte": 62, "infinix": 119, "tecno": 120, "itel": 131, "blackview": 116,
    "ulefone": 124, "doogee": 129, "cubot": 130, "oukitel": 132, "umidigi": 135,
}


class GSMArenaSeleniumScraper:
    def __init__(self, output_dir=".", headless=True):
        self.output_dir = output_dir
        self.phones_data = []
        self.failed_urls = []
        self.scraped_urls = set()
        
        # Setup Chrome options
        chrome_options = Options()
        if headless:
            chrome_options.add_argument("--headless=new")
        chrome_options.add_argument("--disable-blink-features=AutomationControlled")
        chrome_options.add_argument("--disable-dev-shm-usage")
        chrome_options.add_argument("--no-sandbox")
        chrome_options.add_argument("--window-size=1920,1080")
        chrome_options.add_argument("--user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")
        
        # Disable automation flags
        chrome_options.add_experimental_option("excludeSwitches", ["enable-automation"])
        chrome_options.add_experimental_option('useAutomationExtension', False)
        
        print("Starting Chrome browser...")
        self.driver = webdriver.Chrome(options=chrome_options)
        self.driver.execute_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
        print("Browser started successfully!")
        
    def close(self):
        """Close the browser"""
        if self.driver:
            self.driver.quit()
            
    def delay(self):
        """Random delay between requests to appear human"""
        delay = random.uniform(MIN_DELAY, MAX_DELAY)
        time.sleep(delay)
        
    def human_scroll(self):
        """Scroll like a human to trigger lazy loading"""
        scroll_pause = random.uniform(0.5, 1.5)
        total_height = self.driver.execute_script("return document.body.scrollHeight")
        
        # Scroll down in chunks
        current = 0
        while current < total_height:
            scroll_amount = random.randint(300, 600)
            current += scroll_amount
            self.driver.execute_script(f"window.scrollTo(0, {current});")
            time.sleep(scroll_pause)
            
    def get_page(self, url, retries=3):
        """Load a page with retries"""
        for attempt in range(retries):
            try:
                self.driver.get(url)
                
                # Wait for page to load
                WebDriverWait(self.driver, 10).until(
                    EC.presence_of_element_located((By.TAG_NAME, "body"))
                )
                
                # Check for rate limiting
                if "Too Many Requests" in self.driver.page_source or "429" in self.driver.title:
                    wait_time = 120 * (attempt + 1)
                    print(f"Rate limited! Waiting {wait_time} seconds...")
                    time.sleep(wait_time)
                    continue
                    
                return True
                
            except TimeoutException:
                print(f"Timeout loading {url}, attempt {attempt + 1}")
                time.sleep(10)
            except Exception as e:
                print(f"Error loading page: {e}")
                time.sleep(10)
                
        return False
        
    def get_phones_from_brand(self, brand_name, brand_id, max_pages=10):
        """Get all phones from a brand page"""
        phones = []
        page = 1
        
        while page <= max_pages:
            if page == 1:
                url = f"{BASE_URL}{brand_name}-phones-{brand_id}.php"
            else:
                url = f"{BASE_URL}{brand_name}-phones-f-{brand_id}-0-p{page}.php"
            
            print(f"  Loading {brand_name} page {page}...", end=" ")
            
            if not self.get_page(url):
                print("Failed!")
                break
                
            # Scroll to load all content
            self.human_scroll()
            
            # Find phone links
            try:
                makers_div = self.driver.find_element(By.CLASS_NAME, "makers")
                phone_links = makers_div.find_elements(By.TAG_NAME, "a")
                
                page_count = 0
                for link in phone_links:
                    href = link.get_attribute("href")
                    if href and ".php" in href:
                        try:
                            name_span = link.find_element(By.TAG_NAME, "span")
                            name = name_span.text.strip()
                        except:
                            name = "Unknown"
                        phones.append({"name": name, "url": href, "brand": brand_name})
                        page_count += 1
                        
                print(f"Found {page_count} phones.")
                
                if page_count == 0:
                    break
                    
                # Check for next page
                try:
                    nav_pages = self.driver.find_element(By.CLASS_NAME, "nav-pages")
                    next_links = nav_pages.find_elements(By.TAG_NAME, "a")
                    has_next = any(f"-p{page + 1}.php" in l.get_attribute("href") for l in next_links if l.get_attribute("href"))
                    
                    if has_next:
                        page += 1
                        self.delay()
                    else:
                        break
                except:
                    break
                    
            except NoSuchElementException:
                print("No phones found.")
                break
                
        return phones
        
    def parse_phone_specs(self):
        """Extract specs from current page"""
        specs = {"scraped_at": datetime.now().isoformat()}
        
        try:
            # Get phone name
            title = self.driver.find_element(By.CLASS_NAME, "specs-phone-name-title")
            specs["phone_name"] = title.text.strip()
        except:
            pass
            
        try:
            # Find specs table
            specs_list = self.driver.find_element(By.ID, "specs-list")
            tables = specs_list.find_elements(By.TAG_NAME, "table")
            
            for table in tables:
                rows = table.find_elements(By.TAG_NAME, "tr")
                current_category = ""
                
                for row in rows:
                    # Get category from th
                    try:
                        th = row.find_element(By.TAG_NAME, "th")
                        if th.get_attribute("rowspan"):
                            current_category = th.text.strip().upper().replace(" ", "_")
                    except:
                        pass
                    
                    # Get spec name and value
                    try:
                        tds = row.find_elements(By.TAG_NAME, "td")
                        if len(tds) >= 2:
                            spec_name = tds[0].text.strip()
                            spec_value = tds[1].text.strip()
                            
                            col_name = f"{current_category}_{spec_name}".replace(" ", "_").replace(".", "")
                            col_name = re.sub(r'[^\w_]', '', col_name)
                            specs[col_name] = spec_value
                    except:
                        pass
                        
            # Get announced date
            if "LAUNCH_Announced" in specs:
                specs["announced_date"] = specs["LAUNCH_Announced"]
                
        except Exception as e:
            print(f"Error parsing specs: {e}")
            
        return specs
        
    def scrape_phone(self, url, phone_name=None):
        """Scrape a single phone"""
        if not self.get_page(url):
            self.failed_urls.append(url)
            return None
            
        self.human_scroll()
        specs = self.parse_phone_specs()
        specs["url"] = url
        
        if phone_name:
            specs["phone_name"] = phone_name
            
        return specs
        
    def is_phone_in_year_range(self, specs, year_min, year_max):
        """Check if phone is within year range"""
        if not specs:
            return False
            
        announced = specs.get("announced_date", "") or specs.get("LAUNCH_Announced", "")
        status = specs.get("LAUNCH_Status", "")
        
        for year in range(year_min, year_max + 1):
            if str(year) in announced or str(year) in status:
                return True
        return False
        
    def scrape_all_phones(self, phone_list, limit=None, year_min=2022, year_max=2026):
        """Scrape all phones in the list"""
        total = len(phone_list) if limit is None else min(limit, len(phone_list))
        
        print("=" * 60)
        print(f"Scraping {total} phones (filtering: {year_min}-{year_max})")
        if self.scraped_urls:
            print(f"Skipping {len(self.scraped_urls)} already scraped")
        print("=" * 60)
        
        try:
            for i, phone in enumerate(phone_list[:total]):
                url = phone["url"]
                
                if url in self.scraped_urls:
                    print(f"[{i+1}/{total}] Skipping: {phone.get('name', url)}")
                    continue
                    
                print(f"[{i+1}/{total}] Scraping: {phone.get('name', url)}")
                
                specs = self.scrape_phone(url, phone.get("name"))
                
                if specs and self.is_phone_in_year_range(specs, year_min, year_max):
                    self.phones_data.append(specs)
                    self.scraped_urls.add(url)
                    print(f"  ✓ Added")
                elif specs:
                    self.scraped_urls.add(url)
                    print(f"  ✗ Outside date range")
                else:
                    print(f"  ✗ Failed")
                    
                # Auto-save
                if (i + 1) % AUTO_SAVE_INTERVAL == 0:
                    print(f"  [Auto-saving: {len(self.phones_data)} phones]")
                    self.save_progress()
                    
                self.delay()
                
        except KeyboardInterrupt:
            print("\n!!! Interrupted - saving progress !!!")
            self.save_progress()
            raise
            
        print(f"\nScraped {len(self.phones_data)} phones")
        return self.phones_data
        
    def export_to_csv(self, filename):
        """Export to CSV"""
        if not self.phones_data:
            print("No data!")
            return
        filepath = os.path.join(self.output_dir, filename)
        df = pd.DataFrame(self.phones_data)
        df.to_csv(filepath, index=False, encoding='utf-8-sig')
        print(f"Saved: {filepath}")
        
    def export_to_excel(self, filename):
        """Export to Excel"""
        if not self.phones_data:
            print("No data!")
            return
        filepath = os.path.join(self.output_dir, filename)
        df = pd.DataFrame(self.phones_data)
        with pd.ExcelWriter(filepath, engine='openpyxl') as writer:
            df.to_excel(writer, index=False, sheet_name='Phones')
        print(f"Saved: {filepath}")
        
    def export_to_json(self, filename):
        """Export to JSON"""
        if not self.phones_data:
            print("No data!")
            return
        filepath = os.path.join(self.output_dir, filename)
        with open(filepath, 'w', encoding='utf-8') as f:
            json.dump(self.phones_data, f, indent=2, ensure_ascii=False)
        print(f"Saved: {filepath}")
        
    def save_progress(self, filename="selenium_progress.json"):
        """Save progress"""
        filepath = os.path.join(self.output_dir, filename)
        progress = {
            "phones_data": self.phones_data,
            "failed_urls": self.failed_urls,
            "scraped_urls": list(self.scraped_urls),
            "timestamp": datetime.now().isoformat()
        }
        with open(filepath, 'w', encoding='utf-8') as f:
            json.dump(progress, f, indent=2, ensure_ascii=False)
            
    def load_progress(self, filename="selenium_progress.json"):
        """Load progress"""
        filepath = os.path.join(self.output_dir, filename)
        if os.path.exists(filepath):
            with open(filepath, 'r', encoding='utf-8') as f:
                progress = json.load(f)
            self.phones_data = progress.get("phones_data", [])
            self.failed_urls = progress.get("failed_urls", [])
            self.scraped_urls = set(progress.get("scraped_urls", []))
            print(f"Loaded: {len(self.phones_data)} phones, {len(self.scraped_urls)} URLs")
            return True
        return False


def main():
    parser = argparse.ArgumentParser(description="GSMArena Selenium Scraper")
    parser.add_argument("--brand", type=str, required=True, help="Brand to scrape")
    parser.add_argument("--year-min", type=int, default=2022, help="Min year")
    parser.add_argument("--year-max", type=int, default=2026, help="Max year")
    parser.add_argument("--limit", type=int, default=None, help="Limit phones")
    parser.add_argument("--resume", action="store_true", help="Resume previous")
    parser.add_argument("--show-browser", action="store_true", help="Show browser window")
    parser.add_argument("--output", type=str, default=".", help="Output directory")
    
    args = parser.parse_args()
    
    if args.brand.lower() not in BRANDS:
        print(f"Unknown brand: {args.brand}")
        print(f"Available: {', '.join(BRANDS.keys())}")
        return
        
    brand_name = args.brand.lower()
    brand_id = BRANDS[brand_name]
    
    os.makedirs(args.output, exist_ok=True)
    
    scraper = GSMArenaSeleniumScraper(output_dir=args.output, headless=not args.show_browser)
    
    try:
        if args.resume:
            scraper.load_progress()
            
        print(f"\n{'='*60}")
        print(f"Scraping {brand_name} phones ({args.year_min}-{args.year_max})")
        print(f"{'='*60}\n")
        
        # Get phone list
        print("Step 1: Collecting phone URLs...")
        phones = scraper.get_phones_from_brand(brand_name, brand_id)
        print(f"Total phones found: {len(phones)}\n")
        
        # Scrape specs
        print("Step 2: Scraping specifications...")
        scraper.scrape_all_phones(phones, limit=args.limit, year_min=args.year_min, year_max=args.year_max)
        
        # Export
        print("\nStep 3: Exporting...")
        filename = f"{brand_name}_{args.year_min}_{args.year_max}"
        scraper.export_to_csv(f"{filename}.csv")
        scraper.export_to_excel(f"{filename}.xlsx")
        scraper.export_to_json(f"{filename}.json")
        scraper.save_progress()
        
        print(f"\n{'='*60}")
        print(f"Done! Scraped {len(scraper.phones_data)} phones")
        print(f"{'='*60}")
        
    finally:
        scraper.close()


if __name__ == "__main__":
    main()
