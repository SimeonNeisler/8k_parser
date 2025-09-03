from config import dbConfig
from scrapers import EdgarScraper
from utils import TickerCikMapper

def main():
    config = dbConfig()
    #mapper = TickerCikMapper(config)
    #mapper.update_companies_with_ciks()
    
    scraper = EdgarScraper(config)
    
    #submissions = scraper.get_company_submissions('0001674416')
    #scraper.extract_8k_filings(submissions)
    crsp = ('CRSP',"CRISPR Therapeutics AG",'0001674416')
    scraper.process_company(crsp)
    #scraper.download_8k_pdf('0001674416', '0000950170-25-102027', 'crsp-20250804.htm', 'CRSP')



if __name__ == "__main__":
    main()