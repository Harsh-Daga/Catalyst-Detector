"""
BSE/NSE India Market Collector
Collects corporate announcements from Indian stock exchanges
"""

import os
import sys
import time
from datetime import datetime, timedelta
from typing import List, Dict, Optional
from loguru import logger
import httpx
from bs4 import BeautifulSoup
import pandas as pd

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from database.models import db, Company, Filing, JobRun
from utils.cache import get_cache_manager
from utils.rate_limiter import get_rate_limiter
from utils.validators import get_validator


class IndiaMarketCollector:
    """Collect announcements from BSE and NSE"""

    def __init__(self):
        """Initialize India market collector"""
        self.client = httpx.Client(
            timeout=30.0,
            follow_redirects=True,
            headers={
                'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36'
            }
        )
        self.session = db.get_session()

        # Utilities
        self.cache = get_cache_manager()
        self.rate_limiter = get_rate_limiter()
        self.validator = get_validator()

        logger.info("India Market Collector initialized")

    def collect_bse_announcements(self, days: int = 1, limit: Optional[int] = None) -> int:
        """
        Collect BSE corporate announcements
        
        Args:
            days: Number of days to look back
            limit: Maximum announcements to collect
            
        Returns:
            Number of new announcements collected
        """
        logger.info(f"Collecting BSE announcements from last {days} days...")
        
        # BSE announcement URL
        base_url = "https://www.bseindia.com/corporates/ann.aspx"
        
        collected = 0
        
        try:
            # Rate limiting
            self.rate_limiter.wait_if_needed('rss')  # Using 'rss' rate limit for India markets

            # Get announcement page with explicit timeout
            try:
                response = self.client.get(base_url, timeout=10.0)  # 10 second timeout
            except Exception as network_error:
                logger.warning(f"BSE website timeout/unreachable: {network_error}")
                return 0

            soup = BeautifulSoup(response.text, 'html.parser')

            # Parse announcements table
            # Note: BSE structure changes frequently, this is a template
            announcements = self._parse_bse_table(soup)
            
            for ann in announcements[:limit] if limit else announcements:
                try:
                    if self._store_india_announcement(ann, 'BSE'):
                        collected += 1
                        self.rate_limiter.wait_if_needed('rss')  # Rate limiting
                except Exception as e:
                    logger.error(f"Error storing BSE announcement: {e}")
                    continue
            
            logger.info(f"Collected {collected} BSE announcements")
            return collected
            
        except Exception as e:
            logger.error(f"Error collecting BSE announcements: {e}")
            return 0

    def collect_nse_announcements(self, days: int = 1, limit: Optional[int] = None) -> int:
        """
        Collect NSE corporate announcements
        
        Args:
            days: Number of days to look back
            limit: Maximum announcements to collect
            
        Returns:
            Number of new announcements collected
        """
        logger.info(f"Collecting NSE announcements from last {days} days...")
        
        # NSE API endpoint (as of 2025)
        base_url = "https://www.nseindia.com/api/corporate-announcements"
        
        collected = 0
        
        try:
            # Rate limiting
            self.rate_limiter.wait_if_needed('rss')

            # NSE requires cookies from home page first
            try:
                self.client.get("https://www.nseindia.com", timeout=10.0)
                time.sleep(1)
            except Exception as network_error:
                logger.warning(f"NSE website timeout/unreachable: {network_error}")
                return 0

            # Calculate date range
            from_date = (datetime.now() - timedelta(days=days)).strftime("%d-%m-%Y")
            to_date = datetime.now().strftime("%d-%m-%Y")

            params = {
                'index': 'equities',
                'from_date': from_date,
                'to_date': to_date
            }

            try:
                response = self.client.get(base_url, params=params, timeout=10.0)
            except Exception as network_error:
                logger.warning(f"NSE API timeout/unreachable: {network_error}")
                return 0
            data = response.json()
            
            announcements = data.get('data', [])
            
            for ann in announcements[:limit] if limit else announcements:
                try:
                    if self._store_nse_announcement(ann):
                        collected += 1
                        time.sleep(0.5)
                except Exception as e:
                    logger.error(f"Error storing NSE announcement: {e}")
                    continue
            
            logger.info(f"Collected {collected} NSE announcements")
            return collected
            
        except Exception as e:
            logger.error(f"Error collecting NSE announcements: {e}")
            return 0

    def _parse_bse_table(self, soup: BeautifulSoup) -> List[Dict]:
        """Parse BSE announcements from HTML table"""
        announcements = []
        
        try:
            # Find the announcements table
            table = soup.find('table', {'id': 'ctl00_ContentPlaceHolder1_gvData'})
            
            if not table:
                return announcements
            
            rows = table.find_all('tr')[1:]  # Skip header
            
            for row in rows:
                cols = row.find_all('td')
                if len(cols) >= 5:
                    announcement = {
                        'scrip_code': cols[0].text.strip(),
                        'company_name': cols[1].text.strip(),
                        'subject': cols[2].text.strip(),
                        'date': cols[3].text.strip(),
                        'attachment': cols[4].find('a')['href'] if cols[4].find('a') else None
                    }
                    announcements.append(announcement)
            
        except Exception as e:
            logger.error(f"Error parsing BSE table: {e}")
        
        return announcements

    def _store_india_announcement(self, ann: Dict, exchange: str) -> bool:
        """Store India market announcement in database"""
        try:
            # Check if already exists
            existing = self.session.query(Filing).filter_by(
                accession_number=f"{exchange}_{ann.get('scrip_code', '')}_{ann.get('date', '')}"
            ).first()
            
            if existing:
                return False
            
            # Get or create company
            company = self._get_or_create_india_company(
                ann.get('scrip_code', ''),
                ann.get('company_name', ''),
                exchange
            )
            
            # Create filing
            filing = Filing(
                company_id=company.id,
                filing_type='ANNOUNCEMENT',
                filing_date=self._parse_india_date(ann.get('date', '')),
                accession_number=f"{exchange}_{ann.get('scrip_code', '')}_{ann.get('date', '')}",
                url=ann.get('attachment', ''),
                title=ann.get('subject', ''),
                source=exchange,
                processed=False
            )
            
            self.session.add(filing)
            self.session.commit()
            
            return True
            
        except Exception as e:
            logger.error(f"Error storing announcement: {e}")
            self.session.rollback()
            return False

    def _store_nse_announcement(self, ann: Dict) -> bool:
        """Store NSE announcement in database"""
        try:
            # Extract data from NSE format
            symbol = ann.get('symbol', '')
            company_name = ann.get('companyName', '')
            subject = ann.get('subject', '')
            date_str = ann.get('an_dt', '')
            attachment = ann.get('attachmentName', '')
            
            # Check if already exists
            existing = self.session.query(Filing).filter_by(
                accession_number=f"NSE_{symbol}_{date_str}"
            ).first()
            
            if existing:
                return False
            
            # Get or create company
            company = self._get_or_create_india_company(symbol, company_name, 'NSE')
            
            # Create filing
            filing = Filing(
                company_id=company.id,
                filing_type='ANNOUNCEMENT',
                filing_date=self._parse_nse_date(date_str),
                accession_number=f"NSE_{symbol}_{date_str}",
                url=f"https://www.nseindia.com/api/corporate-filing-details?symbol={symbol}",
                title=subject,
                source='NSE',
                metadata_json={
                    'attachment': attachment,
                    'raw_data': ann
                },
                processed=False
            )
            
            self.session.add(filing)
            self.session.commit()
            
            return True
            
        except Exception as e:
            logger.error(f"Error storing NSE announcement: {e}")
            self.session.rollback()
            return False

    def _get_or_create_india_company(self, ticker: str, name: str, exchange: str) -> Company:
        """Get or create Indian company"""
        company = self.session.query(Company).filter_by(
            ticker=ticker,
            exchange=exchange
        ).first()
        
        if company:
            return company
        
        # Create new company
        company = Company(
            ticker=ticker,
            name=name,
            exchange=exchange,
            country='IN',
            sector='Unknown',
            is_active=True
        )
        
        self.session.add(company)
        self.session.commit()
        
        logger.info(f"Created new India company: {ticker} ({exchange})")
        return company

    def _parse_india_date(self, date_str: str) -> datetime:
        """Parse Indian date format (DD-MM-YYYY or DD/MM/YYYY)"""
        try:
            # Try different formats
            for fmt in ['%d-%m-%Y', '%d/%m/%Y', '%d %b %Y']:
                try:
                    return datetime.strptime(date_str.strip(), fmt)
                except:
                    continue
            return datetime.now()
        except:
            return datetime.now()

    def _parse_nse_date(self, date_str: str) -> datetime:
        """Parse NSE date format"""
        try:
            return datetime.strptime(date_str, '%d-%b-%Y')
        except:
            return datetime.now()

    def close(self):
        """Close resources"""
        self.client.close()
        self.session.close()


# CLI
if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description="Collect India market announcements")
    parser.add_argument("--days", type=int, default=1, help="Days to look back")
    parser.add_argument("--exchange", choices=['BSE', 'NSE', 'both'], default='both')
    parser.add_argument("--limit", type=int, default=None)
    
    args = parser.parse_args()
    
    logger.add("data/logs/india_collector.log", rotation="10 MB")
    
    collector = IndiaMarketCollector()
    
    try:
        total = 0
        
        if args.exchange in ['BSE', 'both']:
            total += collector.collect_bse_announcements(args.days, args.limit)
        
        if args.exchange in ['NSE', 'both']:
            total += collector.collect_nse_announcements(args.days, args.limit)
        
        print(f"\n✅ Collected {total} India market announcements")
        
    finally:
        collector.close()
