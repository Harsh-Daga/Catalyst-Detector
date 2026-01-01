"""
Form 4 Insider Trading Collector
Collects insider trading data from SEC Form 4 filings
"""

import os
import sys
from datetime import datetime, timedelta
from typing import List, Optional
from loguru import logger

from edgar import get_filings, set_identity

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from database.models import db, Company, Filing, JobRun
from utils.cache import get_cache_manager
from utils.rate_limiter import get_rate_limiter


class Form4Collector:
    """Collects Form 4 insider trading filings"""

    def __init__(self, user_identity: Optional[str] = None):
        """Initialize Form 4 collector"""
        # Set EDGAR identity
        identity = user_identity or os.getenv("EDGAR_IDENTITY", "Catalyst Detector user@example.com")
        set_identity(identity)

        self.session = db.get_session()
        self.cache = get_cache_manager()
        self.rate_limiter = get_rate_limiter()

        logger.info("Form 4 Collector initialized")

    def collect_form4_filings(self, days: int = 1, limit: Optional[int] = 50) -> int:
        """
        Collect recent Form 4 insider trading filings

        Args:
            days: Number of days to look back
            limit: Maximum filings to collect

        Returns:
            Number of new filings collected
        """
        logger.info(f"Collecting Form 4 filings from last {days} days...")

        job_run = JobRun(
            job_name="Form4_Collection",
            status="running"
        )
        self.session.add(job_run)
        self.session.commit()

        total_collected = 0

        try:
            # Use rate limiter
            self.rate_limiter.wait_if_needed('sec')

            # Get Form 4 filings
            filings = get_filings(form="4", filing_date=f"{days}d")

            if not filings:
                logger.info("No Form 4 filings found")
                job_run.status = "completed"
                job_run.completed_at = datetime.utcnow()
                self.session.commit()
                return 0

            filings_list = list(filings)
            if limit:
                filings_list = filings_list[:limit]

            logger.info(f"Found {len(filings_list)} Form 4 filings")

            for filing in filings_list:
                try:
                    if self._process_form4(filing):
                        total_collected += 1
                except Exception as e:
                    logger.error(f"Error processing Form 4: {e}")
                    continue

            job_run.status = "completed"
            job_run.completed_at = datetime.utcnow()
            job_run.records_processed = total_collected
            self.session.commit()

            logger.info(f"✅ Collected {total_collected} Form 4 filings")
            return total_collected

        except Exception as e:
            job_run.status = "failed"
            job_run.error_message = str(e)
            job_run.completed_at = datetime.utcnow()
            self.session.commit()
            logger.error(f"Form 4 collection failed: {e}")
            return 0

    def _process_form4(self, filing) -> bool:
        """Process a single Form 4 filing"""
        # Check if exists
        existing = self.session.query(Filing).filter_by(
            accession_number=filing.accession_no
        ).first()

        if existing:
            return False

        # Get or create company
        company = self._get_or_create_company(filing)

        # Extract content
        try:
            content = filing.text() if hasattr(filing, 'text') else ""
            if len(content) > 500000:
                content = content[:500000] + "... [truncated]"
        except:
            content = ""

        # Store filing
        new_filing = Filing(
            company_id=company.id,
            filing_type="4",
            filing_date=filing.filing_date,
            accession_number=filing.accession_no,
            url=filing.homepage_url,
            edgar_url=filing.homepage_url,
            title=f"Form 4 - Insider Trading",
            content=content,
            processed=False
        )

        self.session.add(new_filing)
        self.session.commit()

        logger.debug(f"Stored Form 4: {company.ticker} - {filing.filing_date}")
        return True

    def _get_or_create_company(self, filing) -> Company:
        """Get or create company from filing"""
        cik = filing.cik if hasattr(filing, 'cik') else None

        if cik:
            company = self.session.query(Company).filter_by(cik=str(cik).zfill(10)).first()
            if company:
                return company

        ticker = filing.ticker if hasattr(filing, 'ticker') else filing.company[:10].upper().replace(" ", "")

        if ticker:
            company = self.session.query(Company).filter_by(ticker=ticker).first()
            if company:
                if cik and not company.cik:
                    company.cik = str(cik).zfill(10)
                    self.session.commit()
                return company

        company = Company(
            ticker=ticker,
            name=filing.company,
            cik=str(cik).zfill(10) if cik else None,
            exchange="NASDAQ",
            country="US",
            sector="Unknown"
        )

        self.session.add(company)
        self.session.commit()

        logger.info(f"Created company from Form 4: {ticker} - {filing.company}")
        return company

    def close(self):
        """Close database session"""
        self.session.close()
