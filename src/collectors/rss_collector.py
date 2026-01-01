"""
RSS Feed Monitoring System
Monitors company press releases and news via RSS/Atom feeds
"""

import os
import sys
from datetime import datetime, timedelta
from typing import List, Optional, Dict, Set
from urllib.parse import urlparse
import hashlib

import feedparser
import requests
from bs4 import BeautifulSoup
from loguru import logger
from tqdm import tqdm

# Database
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from database.models import db, Company, PressRelease, JobRun
from utils.cache import get_cache_manager
from utils.rate_limiter import get_rate_limiter
from utils.validators import get_validator


class RSSFeedCollector:
    """
    Monitors RSS/Atom feeds for press releases and company announcements
    """

    # Common RSS feed patterns for company IR pages
    FEED_PATTERNS = [
        "/feed",
        "/rss",
        "/rss.xml",
        "/feed.xml",
        "/atom.xml",
        "/investors/rss",
        "/newsroom/feed",
        "/press-releases/feed",
        "/news/rss"
    ]

    # Known news aggregator RSS feeds for business news
    NEWS_SOURCES = {
        'reuters_business': 'https://www.reutersagency.com/feed/?taxonomy=best-topics&post_type=best',
        'bloomberg_markets': 'https://www.bloomberg.com/feed/podcast/bloomberg-markets.xml',
        'wsj_markets': 'https://feeds.content.dowjones.io/public/rss/mw_bulletins',
        'cnbc_earnings': 'https://www.cnbc.com/id/15839135/device/rss/rss.html',
        'businesswire': 'https://www.businesswire.com/portal/site/home/news/rss',
        'prnewswire': 'https://www.prnewswire.com/rss/news-releases-list.rss'
    }

    def __init__(self, user_agent: Optional[str] = None):
        """
        Initialize RSS feed collector

        Args:
            user_agent: Custom user agent string
        """
        self.user_agent = user_agent or "CatalystDetector/1.0 (Financial Research Bot)"
        self.session = requests.Session()
        self.session.headers.update({'User-Agent': self.user_agent})
        
        # Database session
        self.db_session = db.get_session()
        
        # Cache manager
        self.cache = get_cache_manager()
        
        # Rate limiter
        self.rate_limiter = get_rate_limiter()
        
        # Validator
        self.validator = get_validator()
        
        # Cache for deduplication
        self._seen_urls: Set[str] = set()
        self._load_existing_urls()

        logger.info("RSS Feed Collector initialized")

    def _load_existing_urls(self):
        """Load existing press release URLs to avoid duplicates"""
        existing = self.db_session.query(PressRelease.source_url).all()
        self._seen_urls = {url for (url,) in existing if url}
        logger.info(f"Loaded {len(self._seen_urls)} existing press release URLs")

    def discover_company_feed(self, company: Company) -> Optional[str]:
        """
        Try to discover RSS feed for a company

        Args:
            company: Company object

        Returns:
            Feed URL if found, None otherwise
        """
        if not company.website:
            logger.debug(f"No website for {company.ticker}")
            return None

        base_url = company.website.rstrip('/')

        # Try common feed patterns
        for pattern in self.FEED_PATTERNS:
            feed_url = base_url + pattern
            try:
                response = self.session.head(feed_url, timeout=5, allow_redirects=True)
                if response.status_code == 200:
                    logger.info(f"Found feed for {company.ticker}: {feed_url}")
                    return feed_url
            except Exception:
                continue

        # Try to discover from HTML <link> tags
        try:
            response = self.session.get(base_url, timeout=10)
            soup = BeautifulSoup(response.content, 'html.parser')
            
            # Look for RSS/Atom link tags
            feed_links = soup.find_all('link', type=['application/rss+xml', 'application/atom+xml'])
            if feed_links:
                feed_url = feed_links[0].get('href')
                if feed_url:
                    # Make absolute URL
                    if not feed_url.startswith('http'):
                        feed_url = base_url + feed_url
                    logger.info(f"Discovered feed for {company.ticker}: {feed_url}")
                    return feed_url
        except Exception as e:
            logger.debug(f"Could not discover feed for {company.ticker}: {e}")

        return None

    def collect_company_feed(
        self,
        company: Company,
        feed_url: Optional[str] = None,
        days_lookback: int = 7
    ) -> int:
        """
        Collect press releases from a company's RSS feed

        Args:
            company: Company object
            feed_url: RSS feed URL (will auto-discover if not provided)
            days_lookback: Only collect entries from last N days

        Returns:
            Number of new press releases collected
        """
        # Discover feed if not provided
        if not feed_url:
            feed_url = self.discover_company_feed(company)
            if not feed_url:
                logger.warning(f"No RSS feed found for {company.ticker}")
                return 0

        try:
            # Fetch feed with timeout to avoid hanging
            response = self.session.get(feed_url, timeout=10, allow_redirects=True)
            response.raise_for_status()
            feed = feedparser.parse(response.content)
            
            if feed.bozo:
                logger.warning(f"Feed parsing error for {company.ticker}: {feed.bozo_exception}")
                # Continue anyway, some feeds work despite errors

            logger.info(f"Found {len(feed.entries)} entries in {company.ticker} feed")

            cutoff_date = datetime.now() - timedelta(days=days_lookback)
            new_count = 0

            for entry in feed.entries:
                try:
                    # Extract entry date
                    if hasattr(entry, 'published_parsed') and entry.published_parsed:
                        pub_date = datetime(*entry.published_parsed[:6])
                    elif hasattr(entry, 'updated_parsed') and entry.updated_parsed:
                        pub_date = datetime(*entry.updated_parsed[:6])
                    else:
                        pub_date = datetime.now()

                    # Skip if too old
                    if pub_date < cutoff_date:
                        continue

                    # Process entry
                    if self._process_feed_entry(company, entry, feed_url):
                        new_count += 1

                except Exception as e:
                    logger.error(f"Error processing feed entry: {e}")
                    continue

            return new_count

        except Exception as e:
            logger.error(f"Error collecting feed for {company.ticker}: {e}")
            return 0

    def collect_news_feeds(self, days_lookback: int = 1) -> int:
        """
        Collect from aggregated news sources (BusinessWire, PR Newswire, etc.)

        Args:
            days_lookback: Only collect entries from last N days

        Returns:
            Number of new press releases collected
        """
        total_collected = 0
        cutoff_date = datetime.now() - timedelta(days=days_lookback)

        for source_name, feed_url in tqdm(self.NEWS_SOURCES.items(), desc="News sources"):
            try:
                logger.info(f"Collecting from {source_name}")
                
                # Fetch feed with timeout to avoid hanging
                try:
                    response = self.session.get(feed_url, timeout=15, allow_redirects=True)
                    response.raise_for_status()
                    # Parse the response content (feedparser can parse bytes or text)
                    feed = feedparser.parse(response.content)
                except requests.exceptions.Timeout:
                    logger.warning(f"Timeout fetching {source_name} feed (15s), skipping...")
                    continue
                except requests.exceptions.RequestException as e:
                    logger.warning(f"Error fetching {source_name} feed: {e}, skipping...")
                    continue
                except Exception as e:
                    logger.warning(f"Error parsing {source_name} feed: {e}, skipping...")
                    continue

                if not hasattr(feed, 'entries') or not feed.entries:
                    logger.debug(f"No entries found in {source_name} feed")
                    continue

                for entry in feed.entries:
                    try:
                        # Extract date
                        if hasattr(entry, 'published_parsed') and entry.published_parsed:
                            pub_date = datetime(*entry.published_parsed[:6])
                        elif hasattr(entry, 'updated_parsed') and entry.updated_parsed:
                            pub_date = datetime(*entry.updated_parsed[:6])
                        else:
                            pub_date = datetime.now()

                        if pub_date < cutoff_date:
                            continue

                        # Try to match to company
                        company = self._match_entry_to_company(entry)
                        
                        if self._process_feed_entry(company, entry, feed_url, source_name):
                            total_collected += 1

                    except Exception as e:
                        logger.error(f"Error processing entry from {source_name}: {e}")
                        continue

            except Exception as e:
                logger.error(f"Error collecting from {source_name}: {e}")
                continue

        return total_collected

    def _process_feed_entry(
        self,
        company: Optional[Company],
        entry: feedparser.FeedParserDict,
        feed_url: str,
        source_name: Optional[str] = None
    ) -> bool:
        """
        Process a single feed entry and store as press release

        Args:
            company: Company object (can be None for unmatched entries)
            entry: Feed entry
            feed_url: Source feed URL
            source_name: Name of news source

        Returns:
            True if new press release stored, False otherwise
        """
        # Extract URL
        url = entry.get('link', '')
        if not url:
            return False

        # Check if already processed
        if url in self._seen_urls:
            return False

        # Check database
        existing = self.db_session.query(PressRelease).filter_by(source_url=url).first()
        if existing:
            self._seen_urls.add(url)
            return False

        # Extract title
        title = entry.get('title', 'Untitled')

        # Extract content from RSS
        rss_content = ''
        if hasattr(entry, 'content') and entry.content:
            rss_content = entry.content[0].value
        elif hasattr(entry, 'summary'):
            rss_content = entry.summary
        elif hasattr(entry, 'description'):
            rss_content = entry.description

        # Clean HTML from RSS
        if rss_content:
            soup = BeautifulSoup(rss_content, 'html.parser')
            rss_content = soup.get_text(separator='\n', strip=True)

        # Try to fetch full article content from URL
        content = self._fetch_full_article(url) or rss_content

        # Extract published date
        if hasattr(entry, 'published_parsed') and entry.published_parsed:
            pub_date = datetime(*entry.published_parsed[:6])
        elif hasattr(entry, 'updated_parsed') and entry.updated_parsed:
            pub_date = datetime(*entry.updated_parsed[:6])
        else:
            pub_date = datetime.now()

        # Extract tags/categories
        tags = []
        if hasattr(entry, 'tags'):
            tags = [tag.term for tag in entry.tags]

        # Create press release record
        press_release = PressRelease(
            company_id=company.id if company else None,
            published_at=pub_date,
            title=title,
            source_url=url,
            content=content[:50000] if content else '',  # Limit size
            source_name=source_name or self._extract_domain(feed_url),
            tags=tags,
            processed=False
        )

        self.db_session.add(press_release)
        self.db_session.commit()
        
        self._seen_urls.add(url)
        
        logger.debug(f"Stored press release: {title[:60]}")
        return True

    def _match_entry_to_company(self, entry: feedparser.FeedParserDict) -> Optional[Company]:
        """
        Try to match a feed entry to a company in the database

        Args:
            entry: Feed entry

        Returns:
            Company object if matched, None otherwise
        """
        # Extract text to search
        title = entry.get('title', '')
        summary = entry.get('summary', '')
        text = f"{title} {summary}".upper()

        # Try to find ticker symbols (simple pattern)
        import re
        ticker_pattern = r'\b[A-Z]{1,5}\b'
        potential_tickers = re.findall(ticker_pattern, text)

        for ticker in potential_tickers:
            company = self.db_session.query(Company).filter_by(ticker=ticker).first()
            if company:
                return company

        # Try to match by company name
        companies = self.db_session.query(Company).all()
        for company in companies:
            if company.name.upper() in text:
                return company

        return None

    def _fetch_full_article(self, url: str) -> Optional[str]:
        """
        Fetch full article content from URL using web scraping

        Args:
            url: Article URL

        Returns:
            Full article text or None
        """
        try:
            # Skip if URL is from blocked/problematic sites
            blocked_domains = ['prnewswire.com', 'businesswire.com', 'bloomberg.com', 'wsj.com']
            if any(domain in url for domain in blocked_domains):
                return None

            # Use rate limiter
            self.rate_limiter.wait_if_needed('rss')

            # Fetch page with SHORT timeout (5 seconds max)
            response = self.session.get(url, timeout=5)
            response.raise_for_status()

            soup = BeautifulSoup(response.content, 'html.parser')

            # Remove script and style elements
            for script in soup(["script", "style", "nav", "footer", "header", "aside"]):
                script.decompose()

            # Try to find main content area (common patterns)
            article = None
            for selector in ['article', 'main', '.article-content', '.post-content', '#article-body', '.entry-content']:
                if '.' in selector or '#' in selector:
                    article = soup.select_one(selector)
                else:
                    article = soup.find(selector)
                if article:
                    break

            # If no specific article tag, get all paragraphs
            if not article:
                paragraphs = soup.find_all('p')
                if paragraphs:
                    text = '\n\n'.join([p.get_text(strip=True) for p in paragraphs if len(p.get_text(strip=True)) > 50])
                    return text[:20000] if text else None  # Limit to 20KB
                return None

            # Extract text from article
            text = article.get_text(separator='\n', strip=True)

            # Return first 20KB (reasonable size)
            return text[:20000] if len(text) > 100 else None

        except Exception as e:
            logger.debug(f"Could not fetch full article from {url}: {e}")
            return None

    def _extract_domain(self, url: str) -> str:
        """Extract domain from URL"""
        parsed = urlparse(url)
        return parsed.netloc or 'unknown'

    def collect_all_companies(
        self,
        days_lookback: int = 7,
        limit: Optional[int] = None
    ) -> Dict[str, int]:
        """
        Collect RSS feeds from all companies with websites

        Args:
            days_lookback: Days to look back
            limit: Maximum number of companies to process

        Returns:
            Dictionary with collection statistics
        """
        # Create job run record
        job_run = JobRun(
            job_name="RSS_Collection_Companies",
            status="running"
        )
        self.db_session.add(job_run)
        self.db_session.commit()

        stats = {
            'companies_processed': 0,
            'feeds_found': 0,
            'press_releases_collected': 0
        }

        try:
            # Get companies with websites
            query = self.db_session.query(Company).filter(
                Company.website.isnot(None),
                Company.is_active == True
            )

            if limit:
                query = query.limit(limit)

            companies = query.all()
            logger.info(f"Processing {len(companies)} companies")

            for company in tqdm(companies, desc="Companies"):
                try:
                    count = self.collect_company_feed(company, days_lookback=days_lookback)
                    stats['companies_processed'] += 1
                    if count > 0:
                        stats['feeds_found'] += 1
                        stats['press_releases_collected'] += count
                except Exception as e:
                    logger.error(f"Error processing {company.ticker}: {e}")
                    continue

            # Update job run
            job_run.status = "completed"
            job_run.completed_at = datetime.utcnow()
            job_run.records_processed = stats['press_releases_collected']
            self.db_session.commit()

            logger.info(f"✅ Company RSS collection complete: {stats}")
            return stats

        except Exception as e:
            job_run.status = "failed"
            job_run.error_message = str(e)
            job_run.completed_at = datetime.utcnow()
            self.db_session.commit()
            logger.error(f"RSS collection failed: {e}")
            raise

    def run_complete_collection(self, days_lookback: int = 1) -> Dict[str, int]:
        """
        Run complete RSS collection from all sources

        Args:
            days_lookback: Days to look back

        Returns:
            Combined statistics
        """
        logger.info("Starting complete RSS collection...")
        
        stats = {
            'company_feeds': 0,
            'news_feeds': 0,
            'total': 0
        }

        # Collect from news aggregators
        logger.info("Collecting from news aggregators...")
        news_count = self.collect_news_feeds(days_lookback=days_lookback)
        stats['news_feeds'] = news_count

        # Collect from company feeds
        logger.info("Collecting from company RSS feeds...")
        company_stats = self.collect_all_companies(days_lookback=days_lookback)
        stats['company_feeds'] = company_stats['press_releases_collected']

        stats['total'] = stats['company_feeds'] + stats['news_feeds']

        logger.info(f"✅ Complete RSS collection finished: {stats}")
        return stats

    def get_unprocessed_releases(self, limit: Optional[int] = None) -> List[PressRelease]:
        """
        Get press releases that haven't been analyzed yet

        Args:
            limit: Maximum number to return

        Returns:
            List of PressRelease objects
        """
        query = self.db_session.query(PressRelease).filter_by(processed=False)

        if limit:
            query = query.limit(limit)

        return query.all()

    def close(self):
        """Close database session"""
        self.db_session.close()


# CLI interface
if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="RSS Feed Collector")
    parser.add_argument("--days", type=int, default=1, help="Days to look back")
    parser.add_argument("--source", choices=['news', 'companies', 'all'], default='all',
                        help="Collection source")
    parser.add_argument("--limit", type=int, default=None, help="Max companies to process")

    args = parser.parse_args()

    # Setup logging
    logger.add("data/logs/rss_collector.log", rotation="10 MB")

    # Create database if needed
    db.create_tables()

    # Run collector
    collector = RSSFeedCollector()

    try:
        if args.source == 'news':
            count = collector.collect_news_feeds(days_lookback=args.days)
            print(f"\n✅ Collected {count} press releases from news sources")
        elif args.source == 'companies':
            stats = collector.collect_all_companies(
                days_lookback=args.days,
                limit=args.limit
            )
            print(f"\n✅ Company RSS Collection Complete:")
            print(f"  Companies processed: {stats['companies_processed']}")
            print(f"  Feeds found: {stats['feeds_found']}")
            print(f"  Press releases: {stats['press_releases_collected']}")
        else:  # all
            stats = collector.run_complete_collection(days_lookback=args.days)
            print(f"\n✅ Complete RSS Collection:")
            print(f"  News feeds: {stats['news_feeds']}")
            print(f"  Company feeds: {stats['company_feeds']}")
            print(f"  Total: {stats['total']}")

        print(f"\nTo analyze them, run:")
        print(f"  python src/analyzers/run_analysis.py")

    finally:
        collector.close()
