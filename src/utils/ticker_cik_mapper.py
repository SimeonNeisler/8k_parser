#!/usr/bin/env python3
"""
Utility class to map CIK numbers to companies in the database.
This should be used to populate the cik column in the companies table.
"""

import json
import logging
import pandas as pd
import psycopg
from pathlib import Path

class TickerCikMapper:
    def __init__(self, db_config):
        """Initialize the mapper with database configuration"""
        self.db_config = db_config
        self.logger = logging.getLogger(__name__)
        
    def load_company_tickers(self) -> pd.DataFrame:
        """Load company tickers from local JSON file into a pandas DataFrame"""
        try:
            ticker_file = Path("../data/company_tickers.json")
            if not ticker_file.exists():
                raise FileNotFoundError(f"Company tickers file not found: {ticker_file}")
                
            with open(ticker_file, 'r') as f:
                data = json.load(f)
            
            # Convert to DataFrame
            df = pd.DataFrame.from_dict(data, orient='index')
            df['cik_str'] = df['cik_str'].astype(str).str.zfill(10)
            self.logger.info(f"Loaded {len(df)} companies from local tickers file")
            return df
            
        except Exception as e:
            self.logger.error(f"Failed to load company tickers: {e}")
            return pd.DataFrame()

    def get_cik_from_ticker(self, tickers_df: pd.DataFrame, ticker: str) -> str:
        """Get CIK from ticker symbol using pandas DataFrame"""
        if tickers_df.empty:
            return None
        
        try:
            # Match ticker symbol (case-insensitive)
            match = tickers_df[tickers_df['ticker'].str.upper() == ticker.upper()]
            if not match.empty:
                return match.iloc[0]['cik_str']
            
            return None
            
        except Exception as e:
            self.logger.error(f"Error finding CIK for ticker {ticker}: {e}")
            return None

    def update_companies_with_ciks(self):
        """Main function to update all companies in the database with their CIK numbers"""
        logging.basicConfig(level=logging.INFO)
        
        # Load the tickers DataFrame
        tickers_df = self.load_company_tickers()
        if tickers_df.empty:
            self.logger.error("Could not load company tickers data")
            return
        
        try:
            with psycopg.connect(
                host=self.db_config.DB_HOST,
                port=self.db_config.DB_PORT,
                dbname=self.db_config.DB_NAME,
                user=self.db_config.DB_USER,
                password=self.db_config.DB_PASSWORD
            ) as conn:
                with conn.cursor() as cursor:
                    # Get all companies without CIK numbers
                    cursor.execute("SELECT ticker, company_name FROM companies WHERE cik IS NULL OR cik = ''")
                    companies = cursor.fetchall()
                    
                    self.logger.info(f"Found {len(companies)} companies without CIK numbers")
                    
                    updated_count = 0
                    no_matches = 0
                    
                    for ticker, company_name in companies:
                        cik = self.get_cik_from_ticker(tickers_df, ticker)
                        
                        if cik:
                            try:
                                cursor.execute(
                                    "UPDATE companies SET cik = %s WHERE ticker = %s",
                                    (cik, ticker)
                                )
                                self.logger.info(f"✓ Updated: {ticker} -> CIK: {cik}")
                                updated_count += 1
                                
                            except Exception as e:
                                self.logger.error(f"Failed to update CIK for {ticker}: {e}")
                        else:
                            self.logger.warning(f"✗ No CIK found for ticker: {ticker}")
                            no_matches += 1
                    
                    # Commit all updates
                    conn.commit()
                    
                    self.logger.info(f"""
CIK Mapping Complete!
===================
Total companies processed: {len(companies)}
Successfully updated: {updated_count}
No matches found: {no_matches}
                    """)
                    
        except Exception as e:
            self.logger.error(f"Database connection failed: {e}")

if __name__ == "__main__":
    print("Please import your database configuration and create a TickerCikMapper instance")
    print("Example:")
    print("  from config import DatabaseConfig")
    print("  db_config = DatabaseConfig()")
    print("  mapper = TickerCikMapper(db_config)")
    print("  mapper.update_companies_with_ciks()")