"""
Form 13F Institutional Holdings Collector
Collects institutional ownership data from SEC Form 13F filings
"""

import os
import sys
from datetime import datetime
from typing import Optional
from loguru import logger

from edgar import get_filings, set_identity

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from database.models import db, Company, Filing, JobRun
from utils.cache import get_cache_manager
from utils.rate_limiter import get_rate_limiter


class Form13FCollector:
    """Collects Form 13F institutional holdings filings"""

    def __init__(self, user_identity: Optional[str] = None):
        """Initialize Form 13F collector"""
        identity = user_identity or os.getenv("EDGAR_IDENTITY", "Catalyst Detector user@example.com")
        set_identity(identity)

        self.session = db.get_session()
        self.cache = get_cache_manager()
        self.rate_limiter = get_rate_limiter()

        logger.info("Form 13F Collector initialized")

    def collect_form13f_filings(self, days: int = 7, limit: Optional[int] = 50) -> int:
        """
        Collect recent Form 13F institutional holdings filings

        Args:
            days: Number of days to look back
            limit: Maximum filings to collect

        Returns:
            Number of new filings collected
        """
        logger.info(f"Collecting Form 13F filings from last {days} days...")

        job_run = JobRun(
            job_name="Form13F_Collection",
            status="running"
        )
        self.session.add(job_run)
        self.session.commit()

        total_collected = 0

        try:
            self.rate_limiter.wait_if_needed('sec')

            # Get 13F-HR filings (institutional holdings report)
            filings = get_filings(form="13F-HR", filing_date=f"{days}d")

            if not filings:
                logger.info("No Form 13F filings found")
                job_run.status = "completed"
                job_run.completed_at = datetime.utcnow()
                self.session.commit()
                return 0

            filings_list = list(filings)
            if limit:
                filings_list = filings_list[:limit]

            logger.info(f"Found {len(filings_list)} Form 13F filings")

            for filing in filings_list:
                try:
                    if self._process_form13f(filing):
                        total_collected += 1
                except Exception as e:
                    logger.error(f"Error processing Form 13F: {e}")
                    continue

            job_run.status = "completed"
            job_run.completed_at = datetime.utcnow()
            job_run.records_processed = total_collected
            self.session.commit()

            logger.info(f"✅ Collected {total_collected} Form 13F filings")
            return total_collected

        except Exception as e:
            job_run.status = "failed"
            job_run.error_message = str(e)
            job_run.completed_at = datetime.utcnow()
            self.session.commit()
            logger.error(f"Form 13F collection failed: {e}")
            return 0

    def _process_form13f(self, filing) -> bool:
        """Process a single Form 13F filing"""
        existing = self.session.query(Filing).filter_by(
            accession_number=filing.accession_no
        ).first()

        if existing:
            return False

        company = self._get_or_create_company(filing)

        try:
            content = filing.text() if hasattr(filing, 'text') else ""
            if len(content) > 500000:
                content = content[:500000] + "... [truncated]"
        except:
            content = ""

        new_filing = Filing(
            company_id=company.id,
            filing_type="13F-HR",
            filing_date=filing.filing_date,
            accession_number=filing.accession_no,
            url=filing.homepage_url,
            edgar_url=filing.homepage_url,
            title=f"Form 13F - Institutional Holdings",
            content=content,
            processed=False
        )

        self.session.add(new_filing)
        self.session.commit()

        logger.debug(f"Stored Form 13F: {company.ticker} - {filing.filing_date}")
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

        logger.info(f"Created company from Form 13F: {ticker} - {filing.company}")
        return company

    def close(self):
        """Close database session"""
        self.session.close()
