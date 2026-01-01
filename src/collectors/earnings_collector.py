"""
Earnings Call Transcript Collector
Collects earnings call transcripts from open-source Hugging Face datasets
No API keys required - completely free and open source
"""

import os
import sys
from datetime import datetime, timedelta
from typing import List, Optional, Dict, Any
import re
from loguru import logger

# Database
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from database.models import db, Company, EarningsCall, JobRun

try:
    from datasets import load_dataset, Dataset
    HAS_DATASETS = True
except ImportError:
    HAS_DATASETS = False
    logger.warning("datasets library not installed. Install with: pip install datasets")


class EarningsCallCollector:
    """
    Collects earnings call transcripts from open-source Hugging Face datasets.
    
    Uses multiple datasets:
    1. STRUX-Transcripts: 11,950 transcripts from NASDAQ 500 and S&P 500 (2017-2024)
    2. Lamini Earnings Calls QA: Additional transcripts with Q&A
    3. Earnings Transcripts DB: Healthcare/pharma focused transcripts
    
    All datasets are free and require no API keys.
    """
    
    # Hugging Face dataset identifiers
    STRUX_DATASET = "BUILDERlym/STRUX-Transcripts"
    LAMINI_DATASET = "lamini/earnings-calls-qa"
    KURRY_DATASET = "kurry/earnings_transcripts_db"
    
    def __init__(self):
        """Initialize earnings call collector"""
        if not HAS_DATASETS:
            raise ImportError(
                "datasets library required. Install with: pip install datasets"
            )
        
        self.db_session = db.get_session()
        self.datasets_loaded = False
        self.strux_dataset = None
        self.lamini_dataset = None
        self.kurry_dataset = None
        
        logger.info("Earnings Call Collector initialized (using Hugging Face datasets)")
    
    def _load_datasets(self, force_reload: bool = False):
        """
        Load Hugging Face datasets (lazy loading)
        
        Args:
            force_reload: Force reload even if already loaded
        """
        if self.datasets_loaded and not force_reload:
            return
        
        try:
            logger.info("Loading STRUX-Transcripts dataset...")
            self.strux_dataset = load_dataset(self.STRUX_DATASET, split='train')
            logger.info(f"✅ Loaded {len(self.strux_dataset)} STRUX transcripts")
        except Exception as e:
            logger.warning(f"Failed to load STRUX dataset: {e}")
            self.strux_dataset = None
        
        try:
            logger.info("Loading Lamini Earnings Calls QA dataset...")
            self.lamini_dataset = load_dataset(self.LAMINI_DATASET, split='train')
            logger.info(f"✅ Loaded {len(self.lamini_dataset)} Lamini transcripts")
        except Exception as e:
            logger.warning(f"Failed to load Lamini dataset: {e}")
            self.lamini_dataset = None
        
        try:
            logger.info("Loading Kurry Earnings Transcripts DB...")
            self.kurry_dataset = load_dataset(self.KURRY_DATASET, split='train')
            logger.info(f"✅ Loaded {len(self.kurry_dataset)} Kurry transcripts")
        except Exception as e:
            logger.warning(f"Failed to load Kurry dataset: {e}")
            self.kurry_dataset = None
        
        self.datasets_loaded = True
    
    def collect_recent_earnings(
        self, 
        days: int = 30, 
        limit: Optional[int] = None,
        tickers: Optional[List[str]] = None
    ) -> int:
        """
        Collect recent earnings call transcripts from Hugging Face datasets
        
        Args:
            days: Number of days to look back from today
            limit: Maximum number of calls to collect
            tickers: Optional list of specific tickers to collect (None = all)
            
        Returns:
            Number of earnings calls collected
        """
        if not HAS_DATASETS:
            logger.error("datasets library not available")
            return 0
        
        job_run = JobRun(
            job_name="EarningsCall_Collection",
            status="running"
        )
        self.db_session.add(job_run)
        self.db_session.commit()
        
        total_collected = 0
        cutoff_date = datetime.now() - timedelta(days=days)
        
        try:
            # Load datasets
            self._load_datasets()
            
            # Get companies from database
            query = self.db_session.query(Company).filter(
                Company.ticker.isnot(None)
            )
            
            if tickers:
                query = query.filter(Company.ticker.in_(tickers))
            
            companies = query.all()
            
            # Create ticker lookup
            ticker_to_company = {c.ticker.upper(): c for c in companies}
            
            logger.info(f"Collecting earnings calls for {len(companies)} companies (last {days} days)...")
            
            # Collect from STRUX dataset (primary source)
            if self.strux_dataset:
                collected = self._collect_from_strux(
                    ticker_to_company, 
                    cutoff_date, 
                    limit - total_collected if limit else None
                )
                total_collected += collected
            
            # Collect from Lamini dataset
            if self.lamini_dataset and (not limit or total_collected < limit):
                collected = self._collect_from_lamini(
                    ticker_to_company,
                    cutoff_date,
                    limit - total_collected if limit else None
                )
                total_collected += collected
            
            # Collect from Kurry dataset
            if self.kurry_dataset and (not limit or total_collected < limit):
                collected = self._collect_from_kurry(
                    ticker_to_company,
                    cutoff_date,
                    limit - total_collected if limit else None
                )
                total_collected += collected
            
            self.db_session.commit()
            job_run.status = "completed"
            job_run.records_processed = total_collected
            self.db_session.commit()
            
            logger.info(f"✅ Collected {total_collected} earnings calls")
            return total_collected
            
        except Exception as e:
            logger.error(f"Earnings collection error: {e}", exc_info=True)
            job_run.status = "failed"
            job_run.error_message = str(e)
            self.db_session.commit()
            return 0
    
    def _collect_from_strux(
        self,
        ticker_to_company: Dict[str, Company],
        cutoff_date: datetime,
        limit: Optional[int] = None
    ) -> int:
        """
        Collect from STRUX-Transcripts dataset
        
        Args:
            ticker_to_company: Dictionary mapping tickers to Company objects
            cutoff_date: Only collect calls after this date
            limit: Maximum number to collect
            
        Returns:
            Number collected
        """
        collected = 0
        
        try:
            for item in self.strux_dataset:
                if limit and collected >= limit:
                    break
                
                try:
                    # Extract data from STRUX format
                    ticker = item.get('ticker', '').upper().strip()
                    if not ticker or ticker not in ticker_to_company:
                        continue
                    
                    company = ticker_to_company[ticker]
                    
                    # Parse date
                    date_str = item.get('date', '')
                    if not date_str:
                        continue
                    
                    try:
                        # Try various date formats
                        if isinstance(date_str, str):
                            # Try ISO format first
                            if 'T' in date_str:
                                call_date = datetime.fromisoformat(date_str.replace('Z', '+00:00'))
                            else:
                                # Try other formats
                                for fmt in ['%Y-%m-%d', '%m/%d/%Y', '%d/%m/%Y']:
                                    try:
                                        call_date = datetime.strptime(date_str, fmt)
                                        break
                                    except ValueError:
                                        continue
                                else:
                                    continue
                        else:
                            continue
                    except Exception:
                        continue
                    
                    # Check if after cutoff date
                    if call_date < cutoff_date:
                        continue
                    
                    # Check if already exists
                    existing = self.db_session.query(EarningsCall).filter_by(
                        company_id=company.id,
                        call_date=call_date
                    ).first()
                    
                    if existing:
                        continue
                    
                    # Extract transcript content
                    prepared_remarks = item.get('prepared_remarks', '') or ''
                    qa_session = item.get('questions_and_answers', '') or ''
                    
                    # If questions_and_answers is a list, join it
                    if isinstance(qa_session, list):
                        qa_session = '\n\n'.join(str(qa) for qa in qa_session)
                    
                    transcript_text = (prepared_remarks + '\n\n' + qa_session).strip()
                    
                    # Extract quarter info
                    quarter = self._extract_quarter(item.get('quarter', ''), call_date)
                    fiscal_year = call_date.year
                    fiscal_quarter = self._extract_fiscal_quarter(call_date)
                    
                    # Create earnings call
                    earnings_call = EarningsCall(
                        company_id=company.id,
                        call_date=call_date,
                        quarter=quarter,
                        fiscal_year=fiscal_year,
                        fiscal_quarter=fiscal_quarter,
                        transcript_text=transcript_text,
                        prepared_remarks=prepared_remarks,
                        qa_session=qa_session,
                        source='strux_huggingface',
                        processed=False
                    )
                    
                    self.db_session.add(earnings_call)
                    collected += 1
                    
                    if collected % 10 == 0:
                        self.db_session.commit()
                        logger.debug(f"Collected {collected} calls from STRUX...")
                
                except Exception as e:
                    logger.debug(f"Error processing STRUX item: {e}")
                    continue
            
            self.db_session.commit()
            logger.info(f"✅ Collected {collected} calls from STRUX dataset")
            return collected
            
        except Exception as e:
            logger.error(f"Error collecting from STRUX: {e}", exc_info=True)
            return collected
    
    def _collect_from_lamini(
        self,
        ticker_to_company: Dict[str, Company],
        cutoff_date: datetime,
        limit: Optional[int] = None
    ) -> int:
        """
        Collect from Lamini Earnings Calls QA dataset
        
        Args:
            ticker_to_company: Dictionary mapping tickers to Company objects
            cutoff_date: Only collect calls after this date
            limit: Maximum number to collect
            
        Returns:
            Number collected
        """
        collected = 0
        
        try:
            for item in self.lamini_dataset:
                if limit and collected >= limit:
                    break
                
                try:
                    # Lamini format may differ - adapt as needed
                    ticker = item.get('ticker', item.get('symbol', '')).upper().strip()
                    if not ticker or ticker not in ticker_to_company:
                        continue
                    
                    company = ticker_to_company[ticker]
                    
                    # Parse date
                    date_str = item.get('date', item.get('call_date', ''))
                    if not date_str:
                        continue
                    
                    try:
                        if isinstance(date_str, str):
                            if 'T' in date_str:
                                call_date = datetime.fromisoformat(date_str.replace('Z', '+00:00'))
                            else:
                                for fmt in ['%Y-%m-%d', '%m/%d/%Y']:
                                    try:
                                        call_date = datetime.strptime(date_str, fmt)
                                        break
                                    except ValueError:
                                        continue
                                else:
                                    continue
                        else:
                            continue
                    except Exception:
                        continue
                    
                    if call_date < cutoff_date:
                        continue
                    
                    # Check if already exists
                    existing = self.db_session.query(EarningsCall).filter_by(
                        company_id=company.id,
                        call_date=call_date
                    ).first()
                    
                    if existing:
                        continue
                    
                    # Extract transcript
                    transcript_text = item.get('transcript', item.get('text', '')) or ''
                    if not transcript_text:
                        continue
                    
                    # Parse into sections
                    parsed = self._parse_transcript(transcript_text)
                    
                    quarter = self._extract_quarter(item.get('quarter', ''), call_date)
                    fiscal_year = call_date.year
                    fiscal_quarter = self._extract_fiscal_quarter(call_date)
                    
                    earnings_call = EarningsCall(
                        company_id=company.id,
                        call_date=call_date,
                        quarter=quarter,
                        fiscal_year=fiscal_year,
                        fiscal_quarter=fiscal_quarter,
                        transcript_text=transcript_text,
                        prepared_remarks=parsed.get('prepared_remarks', ''),
                        qa_session=parsed.get('qa_session', ''),
                        source='lamini_huggingface',
                        processed=False
                    )
                    
                    self.db_session.add(earnings_call)
                    collected += 1
                    
                    if collected % 10 == 0:
                        self.db_session.commit()
                
                except Exception as e:
                    logger.debug(f"Error processing Lamini item: {e}")
                    continue
            
            self.db_session.commit()
            logger.info(f"✅ Collected {collected} calls from Lamini dataset")
            return collected
            
        except Exception as e:
            logger.error(f"Error collecting from Lamini: {e}", exc_info=True)
            return collected
    
    def _collect_from_kurry(
        self,
        ticker_to_company: Dict[str, Company],
        cutoff_date: datetime,
        limit: Optional[int] = None
    ) -> int:
        """
        Collect from Kurry Earnings Transcripts DB (healthcare/pharma focused)
        
        Args:
            ticker_to_company: Dictionary mapping tickers to Company objects
            cutoff_date: Only collect calls after this date
            limit: Maximum number to collect
            
        Returns:
            Number collected
        """
        collected = 0
        
        try:
            for item in self.kurry_dataset:
                if limit and collected >= limit:
                    break
                
                try:
                    ticker = item.get('ticker', item.get('symbol', '')).upper().strip()
                    if not ticker or ticker not in ticker_to_company:
                        continue
                    
                    company = ticker_to_company[ticker]
                    
                    date_str = item.get('date', item.get('call_date', ''))
                    if not date_str:
                        continue
                    
                    try:
                        if isinstance(date_str, str):
                            if 'T' in date_str:
                                call_date = datetime.fromisoformat(date_str.replace('Z', '+00:00'))
                            else:
                                for fmt in ['%Y-%m-%d', '%m/%d/%Y']:
                                    try:
                                        call_date = datetime.strptime(date_str, fmt)
                                        break
                                    except ValueError:
                                        continue
                                else:
                                    continue
                        else:
                            continue
                    except Exception:
                        continue
                    
                    if call_date < cutoff_date:
                        continue
                    
                    existing = self.db_session.query(EarningsCall).filter_by(
                        company_id=company.id,
                        call_date=call_date
                    ).first()
                    
                    if existing:
                        continue
                    
                    transcript_text = item.get('transcript', item.get('text', '')) or ''
                    if not transcript_text:
                        continue
                    
                    parsed = self._parse_transcript(transcript_text)
                    
                    quarter = self._extract_quarter(item.get('quarter', ''), call_date)
                    fiscal_year = call_date.year
                    fiscal_quarter = self._extract_fiscal_quarter(call_date)
                    
                    earnings_call = EarningsCall(
                        company_id=company.id,
                        call_date=call_date,
                        quarter=quarter,
                        fiscal_year=fiscal_year,
                        fiscal_quarter=fiscal_quarter,
                        transcript_text=transcript_text,
                        prepared_remarks=parsed.get('prepared_remarks', ''),
                        qa_session=parsed.get('qa_session', ''),
                        source='kurry_huggingface',
                        processed=False
                    )
                    
                    self.db_session.add(earnings_call)
                    collected += 1
                    
                    if collected % 10 == 0:
                        self.db_session.commit()
                
                except Exception as e:
                    logger.debug(f"Error processing Kurry item: {e}")
                    continue
            
            self.db_session.commit()
            logger.info(f"✅ Collected {collected} calls from Kurry dataset")
            return collected
            
        except Exception as e:
            logger.error(f"Error collecting from Kurry: {e}", exc_info=True)
            return collected
    
    def _extract_quarter(self, quarter_str: str, call_date: datetime) -> Optional[str]:
        """
        Extract quarter string from various formats
        
        Args:
            quarter_str: Quarter string from dataset
            call_date: Call date as fallback
            
        Returns:
            Quarter string like "Q1 2024"
        """
        if quarter_str:
            # Clean and return if valid format
            quarter_str = str(quarter_str).strip()
            if re.match(r'Q[1-4]\s*\d{4}', quarter_str, re.I):
                return quarter_str.upper()
        
        # Fallback: calculate from date
        month = call_date.month
        if month in [1, 2, 3]:
            return f"Q1 {call_date.year}"
        elif month in [4, 5, 6]:
            return f"Q2 {call_date.year}"
        elif month in [7, 8, 9]:
            return f"Q3 {call_date.year}"
        else:
            return f"Q4 {call_date.year}"
    
    def _extract_fiscal_quarter(self, call_date: datetime) -> int:
        """
        Extract fiscal quarter number (1-4) from date
        
        Args:
            call_date: Call date
            
        Returns:
            Quarter number (1-4)
        """
        month = call_date.month
        if month in [1, 2, 3]:
            return 1
        elif month in [4, 5, 6]:
            return 2
        elif month in [7, 8, 9]:
            return 3
        else:
            return 4
    
    def _parse_transcript(self, transcript_text: str) -> Dict[str, str]:
        """
        Parse transcript into prepared remarks and Q&A sections
        
        Args:
            transcript_text: Full transcript text
            
        Returns:
            Dictionary with 'prepared_remarks' and 'qa_session' keys
        """
        if not transcript_text:
            return {'prepared_remarks': '', 'qa_session': ''}
        
        # Common patterns in earnings transcripts
        qa_patterns = [
            r'Question-and-Answer Session',
            r'Q&A Session',
            r'Questions and Answers',
            r'Operator.*?Question',
            r'Question & Answer',
            r'Q\s*&\s*A',
        ]
        
        prepared_remarks = transcript_text
        qa_session = ""
        
        for pattern in qa_patterns:
            match = re.search(pattern, transcript_text, re.IGNORECASE | re.DOTALL)
            if match:
                split_pos = match.start()
                prepared_remarks = transcript_text[:split_pos].strip()
                qa_session = transcript_text[split_pos:].strip()
                break
        
        return {
            'prepared_remarks': prepared_remarks,
            'qa_session': qa_session
        }
    
    def close(self):
        """Close database session"""
        if self.db_session:
            self.db_session.close()
