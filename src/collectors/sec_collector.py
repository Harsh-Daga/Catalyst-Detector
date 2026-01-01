"""
SEC Filing Collector using edgartools
Collects 8-K, 10-K, 10-Q filings from SEC EDGAR
"""

import os
from datetime import datetime, timedelta
from typing import List, Optional
from loguru import logger
from tqdm import tqdm

# Edgar tools
from edgar import get_filings, get_current_filings, set_identity

# Database
import sys
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from database.models import db, Company, Filing, JobRun
from utils.cache import get_cache_manager
from utils.rate_limiter import get_rate_limiter
from utils.validators import get_validator


class SECCollector:
    """Collects SEC filings and stores them in database"""

    def __init__(self, user_identity: Optional[str] = None):
        """
        Initialize SEC collector

        Args:
            user_identity: "Your Name your@email.com" for SEC EDGAR
        """
        # Set EDGAR identity (required by SEC)
        identity = user_identity or os.getenv("EDGAR_IDENTITY", "Catalyst Detector user@example.com")
        set_identity(identity)
        logger.info(f"SEC Collector initialized with identity: {identity}")

        # Database session
        self.session = db.get_session()
        
        # Cache manager
        self.cache = get_cache_manager()
        
        # Rate limiter
        self.rate_limiter = get_rate_limiter()
        
        # Validator
        self.validator = get_validator()

    def collect_filings(
        self,
        filing_types: List[str] = None,
        days: int = 1,
        limit: Optional[int] = None
    ) -> int:
        """
        Collect recent SEC filings

        Args:
            filing_types: List of filing types to collect (e.g., ['8-K', '10-K'])
            days: Number of days to look back
            limit: Maximum number of filings to collect

        Returns:
            Number of new filings collected
        """
        if filing_types is None:
            filing_types = ['8-K']  # Default to 8-K (material events)

        # Create job run record
        job_run = JobRun(
            job_name="SEC_Collection",
            status="running"
        )
        self.session.add(job_run)
        self.session.commit()

        total_collected = 0

        try:
            for filing_type in filing_types:
                logger.info(f"Collecting {filing_type} filings from last {days} days...")

                # For recent filings (last 1-2 days), use get_current_filings for real-time data
                # For older filings, use get_filings with year/quarter
                try:
                    if days <= 2:
                        # Use get_current_filings for recent filings (today + past 24 hours)
                        filings_result = get_current_filings(form=filing_type, page_size=None)
                        filings = list(filings_result) if filings_result else []
                        
                        # Filter by date if needed
                        if days < 2:
                            cutoff_date = datetime.now() - timedelta(days=days)
                            filings = [f for f in filings if f.filing_date >= cutoff_date.date()]
                    else:
                        # Use get_filings for older filings
                        # Calculate year and quarter
                        end_date = datetime.now()
                        start_date = end_date - timedelta(days=days)
                        
                        # Get all years and quarters in range
                        years = list(range(start_date.year, end_date.year + 1))
                        filings = []
                        
                        for year in years:
                            # Determine quarters to check
                            if year == start_date.year and year == end_date.year:
                                # Same year - check specific quarters
                                start_quarter = (start_date.month - 1) // 3 + 1
                                end_quarter = (end_date.month - 1) // 3 + 1
                                quarters = list(range(start_quarter, end_quarter + 1))
                            elif year == start_date.year:
                                # First year - check from start quarter to Q4
                                start_quarter = (start_date.month - 1) // 3 + 1
                                quarters = list(range(start_quarter, 5))
                            elif year == end_date.year:
                                # Last year - check Q1 to end quarter
                                end_quarter = (end_date.month - 1) // 3 + 1
                                quarters = list(range(1, end_quarter + 1))
                            else:
                                # Middle years - check all quarters
                                quarters = [1, 2, 3, 4]
                            
                            # Get filings for this year and quarters
                            for quarter in quarters:
                                try:
                                    year_filings = get_filings(
                                        year=year,
                                        quarter=quarter,
                                        form=filing_type
                                    )
                                    if year_filings:
                                        # Filter by date range
                                        date_str = start_date.strftime("%Y-%m-%d")
                                        end_date_str = end_date.strftime("%Y-%m-%d")
                                        date_range = f"{date_str}:{end_date_str}"
                                        filtered = get_filings(
                                            year=year,
                                            quarter=quarter,
                                            form=filing_type,
                                            filing_date=date_range
                                        )
                                        if filtered:
                                            filings.extend(list(filtered))
                                except Exception as e:
                                    logger.warning(f"Error fetching {filing_type} for {year} Q{quarter}: {e}")
                                    continue

                    # Apply limit if specified
                    if limit and len(filings) > limit:
                        filings = filings[:limit]

                    logger.info(f"Found {len(filings)} {filing_type} filings")

                    # Process each filing
                    for filing in tqdm(filings, desc=f"Processing {filing_type}"):
                        try:
                            if self._process_filing(filing):
                                total_collected += 1
                        except Exception as e:
                            logger.error(f"Error processing filing {filing.accession_no}: {e}")
                            continue

                except Exception as e:
                    logger.error(f"Error fetching {filing_type} filings: {e}")
                    continue

            # Update job run
            job_run.status = "completed"
            job_run.completed_at = datetime.utcnow()
            job_run.records_processed = total_collected
            self.session.commit()

            logger.info(f"✅ Collection complete! {total_collected} new filings")
            return total_collected

        except Exception as e:
            job_run.status = "failed"
            job_run.error_message = str(e)
            job_run.completed_at = datetime.utcnow()
            self.session.commit()
            logger.error(f"Collection failed: {e}")
            raise

    def _process_filing(self, filing) -> bool:
        """
        Process a single filing and store in database

        Args:
            filing: Edgar filing object

        Returns:
            True if new filing was stored, False if already exists
        """
        # Check if filing already exists
        existing = self.session.query(Filing).filter_by(
            accession_number=filing.accession_no
        ).first()

        if existing:
            return False  # Already have this filing

        # Get or create company
        company = self._get_or_create_company(filing)

        # Extract filing content
        try:
            # Get the main document text
            if hasattr(filing, 'text'):
                content = filing.text()
            elif hasattr(filing, 'html'):
                html_content = filing.html()
                # Simple HTML stripping (we'll improve this later)
                from bs4 import BeautifulSoup
                soup = BeautifulSoup(html_content, 'html.parser')
                content = soup.get_text(separator='\n', strip=True)
            else:
                content = ""

            # Limit content size (SQLite can handle it, but let's be reasonable)
            if len(content) > 500000:  # 500KB limit
                content = content[:500000] + "... [truncated]"

        except Exception as e:
            logger.warning(f"Could not extract content for {filing.accession_no}: {e}")
            content = ""

        # Create filing record
        new_filing = Filing(
            company_id=company.id,
            filing_type=filing.form,
            filing_date=filing.filing_date,
            accession_number=filing.accession_no,
            url=filing.homepage_url,
            edgar_url=filing.homepage_url,
            title=getattr(filing, 'description', '') or f"{filing.form} Filing",
            content=content,
            html_content=str(getattr(filing, 'html', lambda: '')()[:100000]) if hasattr(filing, 'html') else "",  # Limited HTML
            processed=False  # Will be analyzed later
        )

        self.session.add(new_filing)
        self.session.commit()

        logger.debug(f"Stored filing: {company.ticker} - {filing.form} - {filing.filing_date}")
        return True

    def _get_or_create_company(self, filing) -> Company:
        """
        Get existing company or create new one

        Args:
            filing: Edgar filing object

        Returns:
            Company object
        """
        # Get CIK (most reliable identifier)
        cik = filing.cik if hasattr(filing, 'cik') else None

        # Check by CIK first (most reliable)
        if cik:
            company = self.session.query(Company).filter_by(cik=str(cik).zfill(10)).first()
            if company:
                return company

        # Try to get ticker
        ticker = None
        if hasattr(filing, 'ticker'):
            ticker = filing.ticker
        elif hasattr(filing, 'tickers') and filing.tickers:
            ticker = filing.tickers[0] if isinstance(filing.tickers, list) else filing.tickers

        if not ticker:
            # Extract from company name
            ticker = filing.company[:10].upper().replace(" ", "").replace(".", "").replace(",", "")

        # Check by ticker
        if ticker:
            company = self.session.query(Company).filter_by(ticker=ticker).first()
            if company:
                # Update CIK if we have it
                if cik and not company.cik:
                    company.cik = str(cik).zfill(10)
                    self.session.commit()
                return company

        # Create new company with proper CIK
        company = Company(
            ticker=ticker,
            name=filing.company,
            cik=str(cik).zfill(10) if cik else None,
            exchange="NASDAQ",  # Default
            country="US",
            sector="Unknown"
        )

        self.session.add(company)
        self.session.commit()

        logger.info(f"Created new company: {ticker} - {filing.company} (CIK: {cik})")
        return company

    def get_unprocessed_filings(self, limit: Optional[int] = None) -> List[Filing]:
        """
        Get filings that haven't been analyzed yet

        Args:
            limit: Maximum number of filings to return

        Returns:
            List of Filing objects
        """
        query = self.session.query(Filing).filter_by(processed=False)

        if limit:
            query = query.limit(limit)

        return query.all()

    def close(self):
        """Close database session"""
        self.session.close()


# CLI interface
if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Collect SEC filings")
    parser.add_argument("--days", type=int, default=1, help="Number of days to look back")
    parser.add_argument("--types", nargs="+", default=["8-K"], help="Filing types to collect")
    parser.add_argument("--limit", type=int, default=None, help="Maximum filings to collect")
    parser.add_argument("--identity", type=str, default=None, help="EDGAR identity")

    args = parser.parse_args()

    # Setup logging
    logger.add("data/logs/sec_collector.log", rotation="10 MB")

    # Create database if it doesn't exist
    db.create_tables()

    # Run collector
    collector = SECCollector(user_identity=args.identity)

    try:
        count = collector.collect_filings(
            filing_types=args.types,
            days=args.days,
            limit=args.limit
        )
        print(f"\n✅ Collected {count} new filings!")
        print(f"\nTo analyze them, run:")
        print(f"  python src/analyzers/run_analysis.py")

    finally:
        collector.close()
