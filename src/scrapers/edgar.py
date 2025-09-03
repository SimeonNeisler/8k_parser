import time
import logging
import psycopg
import requests
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import List, Dict, Optional, Tuple
import json

class EdgarScraper:
    def __init__(self, db_config, user_agent: str = "8K Parser simeon.neisler@gmail.com"):
        self.db_config = db_config
        self.base_url = "https://data.sec.gov"
        self.user_agent = user_agent
        self.query_headers = {
            "User-Agent": self.user_agent,
            "Accept-Encoding": "gzip, deflate",
            "Host": "data.sec.gov"
        }
        self.download_headers = {
            "User-Agent": self.user_agent,
            "Accept-Encoding": "gzip, deflate",
            "Host": "www.sec.gov"
        }
        self.rate_limit_delay = 0.3  # 10 requests per second = 0.1 seconds between requests
        self.last_request_time = 0
        self.base_output_dir = Path("data/8k_filings")
        
        logging.basicConfig(level=logging.INFO)
        self.logger = logging.getLogger(__name__)
    
    def get_cik_from_db(self, ticker: str) -> Optional[str]:
        """Get CIK from database for a given ticker"""
        try:
            with psycopg.connect(
                host=self.db_config.DB_HOST,
                port=self.db_config.DB_PORT,
                dbname=self.db_config.DB_NAME,
                user=self.db_config.DB_USER,
                password=self.db_config.DB_PASSWORD
            ) as conn:
                with conn.cursor() as cursor:
                    cursor.execute("SELECT cik FROM companies WHERE ticker = %s AND cik IS NOT NULL", (ticker,))
                    result = cursor.fetchone()
                    if result:
                        return result[0]
                    else:
                        self.logger.warning(f"No CIK found in database for ticker: {ticker}")
                        return None
                        
        except Exception as e:
            self.logger.error(f"Database query failed for ticker {ticker}: {e}")
            return None
    
    def _rate_limit(self):
        current_time = time.time()
        time_since_last = current_time - self.last_request_time
        if time_since_last < self.rate_limit_delay:
            time.sleep(self.rate_limit_delay - time_since_last)
        self.last_request_time = time.time()
    
    def _make_request(self, url: str, headers, timeout: int = 30) -> Optional[requests.Response]:
        self._rate_limit()
        try:
            response = requests.get(url, headers=headers, timeout=timeout)
            print(response)
            response.raise_for_status()
            return response
        except requests.exceptions.RequestException as e:
            self.logger.error(f"Request failed for {url}: {e}")
            return None
    
    def get_companies_from_db(self) -> List[Tuple[str, str, str]]:
        try:
            with psycopg.connect(
                host=self.db_config.DB_HOST,
                port=self.db_config.DB_PORT,
                dbname=self.db_config.DB_NAME,
                user=self.db_config.DB_USER,
                password=self.db_config.DB_PASSWORD
            ) as conn:
                with conn.cursor() as cursor:
                    cursor.execute("SELECT ticker, company_name, cik FROM companies WHERE alpaca_tradable = true")
                    companies = cursor.fetchall()
            
            self.logger.info(f"Retrieved {len(companies)} Alpaca-tradable companies from database")
            return companies
            
        except Exception as e:
            self.logger.error(f"Database connection failed: {e}")
            return []
    
    
    def get_company_submissions(self, cik: str) -> Optional[Dict]:
        url = f"{self.base_url}/submissions/CIK{cik}.json"
        response = self._make_request(url, self.query_headers)
        
        if response:
            try:
                return response.json()
            except json.JSONDecodeError as e:
                self.logger.error(f"Error parsing JSON for CIK {cik}: {e}")
        
        return None
    
    def extract_8k_filings(self, submissions_data: Dict, limit: int = 10) -> List[Dict]:
        filings = []
        recent_filings = submissions_data.get('filings', {}).get('recent', {})
        
        if not recent_filings:
            return filings
        forms = recent_filings.get('form', [])
        accession_numbers = recent_filings.get('accessionNumber', [])
        filing_dates = recent_filings.get('filingDate', [])
        primary_documents = recent_filings.get('primaryDocument', [])
        
        for i, form in enumerate(forms):
            if form == '8-K' and len(filings) < limit:
                if i < len(accession_numbers) and i < len(filing_dates) and i < len(primary_documents):
                    filings.append({
                        'accession_number': accession_numbers[i],
                        'filing_date': filing_dates[i],
                        'primary_document': primary_documents[i],
                        'form': form
                    })
        return filings
    
    def download_8k_pdf(self, cik: str, accession_number: str, primary_document: str, ticker: str) -> bool:
        accession_no_dashes = accession_number.replace('-', '')
        pdf_url = f"https://www.sec.gov/Archives/edgar/data/{cik}/{accession_no_dashes}/{primary_document}"
        
        response = self._make_request(pdf_url, self.download_headers)
        if not response:
            return False
        
        # Create ticker-specific directory
        ticker_dir = self.base_output_dir / ticker.upper()
        ticker_dir.mkdir(parents=True, exist_ok=True)
        
        filename = f"{ticker}_{accession_number}_{primary_document}"
        filepath = ticker_dir / filename
        
        try:
            with open(filepath, 'wb') as f:
                f.write(response.content)
            
            self.logger.info(f"Downloaded: {filename} to {ticker_dir}")
            return True
            
        except Exception as e:
            self.logger.error(f"Error saving file {filename}: {e}")
            return False
    
    def process_company(self, company_data: Tuple[str, str, str]) -> List[Dict]:
        ticker, company_name, cik = company_data
        self.logger.info(f"Processing {ticker} - {company_name}")
        
        if not cik:
            self.logger.warning(f"Could not find CIK in database for ticker: {ticker}")
            return []
        
        submissions = self.get_company_submissions(cik)
        if not submissions:
            self.logger.warning(f"Could not get submissions for {ticker} (CIK: {cik})")
            return []
        
        filings = self.extract_8k_filings(submissions, limit=10)
        successful_downloads = []
        
        print("downloading 8ks")
        for filing in filings:
            success = self.download_8k_pdf(
                cik=cik,
                accession_number=filing['accession_number'],
                primary_document=filing['primary_document'],
                ticker=ticker
            )
            print(success)
            
            if success:
                filing['ticker'] = ticker
                filing['company_name'] = company_name
                filing['cik'] = cik
                successful_downloads.append(filing)
        
        self.logger.info(f"Downloaded {len(successful_downloads)} 8-K filings for {ticker}")
        return successful_downloads
    
    def scrape_8k_reports(self, max_workers: int = 5) -> List[Dict]:
        companies = self.get_companies_from_db()
        if not companies:
            self.logger.error("No companies retrieved from database")
            return []
        
        all_filings = []
        
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            future_to_company = {
                executor.submit(self.process_company, company): company 
                for company in companies
            }
            
            for future in as_completed(future_to_company):
                company = future_to_company[future]
                try:
                    filings = future.result()
                    all_filings.extend(filings)
                except Exception as e:
                    ticker = company[0]
                    self.logger.error(f"Error processing {ticker}: {e}")
        
        self.logger.info(f"Total 8-K filings downloaded: {len(all_filings)}")
        return all_filings