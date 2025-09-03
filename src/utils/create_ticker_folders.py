#!/usr/bin/env python3

import os
import psycopg
from pathlib import Path
import sys

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config.config import dbConfig

def get_company_tickers():
    """
    Connect to the pharma_trade database and fetch all company tickers.
    """
    try:
        connection = psycopg.connect(
            host=dbConfig.DB_HOST,
            port=dbConfig.DB_PORT,
            dbname=dbConfig.DB_NAME,
            user=dbConfig.DB_USER,
            password=dbConfig.DB_PASSWORD
        )
        
        cursor = connection.cursor()
        
        # Query to get all unique ticker symbols from the database
        # Adjust the table name and column name as needed based on your schema
        cursor.execute("SELECT DISTINCT ticker FROM companies WHERE ticker IS NOT NULL")
        
        tickers = [row[0] for row in cursor.fetchall()]
        
        cursor.close()
        connection.close()
        
        return tickers
        
    except psycopg.Error as e:
        print(f"Error connecting to PostgreSQL database: {e}")
        return []
    except Exception as e:
        print(f"Unexpected error: {e}")
        return []

def create_ticker_folders(tickers, base_path):
    """
    Create folders for each ticker symbol in the specified base path.
    """
    created_folders = []
    skipped_folders = []
    
    for ticker in tickers:
        if not ticker:  # Skip empty or None tickers
            continue
            
        # Clean ticker symbol (remove any invalid characters for folder names)
        clean_ticker = "".join(c for c in ticker if c.isalnum() or c in ('-', '_')).upper()
        
        folder_path = Path(base_path) / clean_ticker
        
        try:
            folder_path.mkdir(parents=True, exist_ok=True)
            if folder_path.exists():
                created_folders.append(clean_ticker)
            else:
                print(f"Failed to create folder for ticker: {clean_ticker}")
        except Exception as e:
            print(f"Error creating folder for ticker {clean_ticker}: {e}")
            continue
    
    return created_folders, skipped_folders

def main():
    """
    Main function to pull tickers and create folders.
    """
    print("Fetching company tickers from pharma_trade database...")
    
    # Get tickers from database
    tickers = get_company_tickers()
    
    if not tickers:
        print("No tickers found or unable to connect to database.")
        return
    
    print(f"Found {len(tickers)} unique tickers.")
    
    # Define the base path for 8k filings
    project_root = Path(__file__).parent.parent.parent
    base_path = project_root / "data" / "8k_filings"
    
    # Ensure the base directory exists
    base_path.mkdir(parents=True, exist_ok=True)
    
    print(f"Creating folders in: {base_path}")
    
    # Create folders for each ticker
    created_folders, skipped_folders = create_ticker_folders(tickers, base_path)
    
    print(f"\nSummary:")
    print(f"- Total tickers processed: {len(tickers)}")
    print(f"- Folders created/verified: {len(created_folders)}")
    
    if created_folders:
        print("\nFolders created for tickers:")
        for folder in sorted(created_folders)[:10]:  # Show first 10
            print(f"  - {folder}")
        if len(created_folders) > 10:
            print(f"  ... and {len(created_folders) - 10} more")

if __name__ == "__main__":
    main()