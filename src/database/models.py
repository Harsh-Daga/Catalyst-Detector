"""
Complete Production Database Models
PostgreSQL + TimescaleDB for time-series optimization
"""

from sqlalchemy import create_engine, Column, Integer, String, Text, DateTime, Float, Boolean, ForeignKey, JSON, TypeDecorator, Index
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, relationship, joinedload, selectinload
from sqlalchemy.types import TypeEngine
from datetime import datetime
import os

# Import PostgreSQL-specific types, but provide fallbacks
try:
    from sqlalchemy.dialects.postgresql import JSONB as PG_JSONB, ARRAY as PG_ARRAY
    HAS_POSTGRES_TYPES = True
except ImportError:
    PG_JSONB = None
    PG_ARRAY = None
    HAS_POSTGRES_TYPES = False

Base = declarative_base()

# Determine if we're using SQLite based on environment
USE_SQLITE = os.getenv('POSTGRES_HOST') is None

# Use appropriate types based on database
if USE_SQLITE or not HAS_POSTGRES_TYPES:
    # SQLite: use JSON for both JSONB and arrays (SQLite stores arrays as JSON)
    JSONB = JSON
    # For SQLite, ARRAY_TYPE just returns JSON directly
    ARRAY_TYPE = lambda item_type: JSON
else:
    # PostgreSQL: use JSONB and ARRAY
    JSONB = PG_JSONB
    ARRAY_TYPE = PG_ARRAY


class Company(Base):
    """Company master data"""
    __tablename__ = 'companies'
    __table_args__ = {} if USE_SQLITE else {'schema': 'catalyst'}

    id = Column(Integer, primary_key=True)
    ticker = Column(String(20), unique=True, nullable=False, index=True)
    name = Column(String(255), nullable=False)
    cik = Column(String(20), unique=True, index=True)  # SEC CIK number
    exchange = Column(String(10), nullable=False, index=True)  # NASDAQ, NYSE, BSE, NSE
    country = Column(String(2), nullable=False, index=True)  # US, IN
    sector = Column(String(100), index=True)
    industry = Column(String(100), index=True)
    market_cap = Column(Integer)
    website = Column(String(255))
    description = Column(Text)
    employees = Column(Integer)
    
    # Additional metadata
    metadata_json = Column(JSONB)
    is_active = Column(Boolean, default=True, index=True)
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    filings = relationship("Filing", back_populates="company", cascade="all, delete-orphan")
    catalysts = relationship("Catalyst", back_populates="company", cascade="all, delete-orphan")
    earnings_calls = relationship("EarningsCall", back_populates="company", cascade="all, delete-orphan")
    press_releases = relationship("PressRelease", back_populates="company", cascade="all, delete-orphan")
    watchlists = relationship("WatchlistItem", back_populates="company")


class Filing(Base):
    """SEC and India regulatory filings"""
    __tablename__ = 'filings'
    __table_args__ = {} if USE_SQLITE else {'schema': 'catalyst'}

    id = Column(Integer, primary_key=True)
    company_id = Column(Integer, ForeignKey('companies.id'), nullable=False, index=True)
    
    # Filing metadata
    filing_type = Column(String(20), nullable=False, index=True)  # 8-K, 10-K, 10-Q, etc.
    filing_date = Column(DateTime, nullable=False, index=True)
    acceptance_datetime = Column(DateTime)
    accession_number = Column(String(50), unique=True, index=True)
    
    # URLs and sources
    url = Column(Text)
    edgar_url = Column(Text)
    source = Column(String(20), default='SEC', index=True)  # SEC, BSE, NSE
    
    # Content
    title = Column(Text)
    content = Column(Text)  # Main text content
    html_content = Column(Text)  # Original HTML
    
    # Filing items (for 8-K)
    items = Column(JSON if USE_SQLITE else PG_ARRAY(String))  # ['1.01', '2.01', etc.]
    
    # Analysis flags
    processed = Column(Boolean, default=False, index=True)
    analyzed = Column(Boolean, default=False, index=True)
    vectorized = Column(Boolean, default=False, index=True)
    
    # Analysis results
    sentiment_score = Column(Float)  # -1 to 1
    sentiment_label = Column(String(20))  # positive, negative, neutral
    sentiment_confidence = Column(Float)
    
    # Key extractions
    key_topics = Column(JSON if USE_SQLITE else PG_ARRAY(String))
    key_entities = Column(JSON if USE_SQLITE else PG_ARRAY(String))
    key_numbers = Column(JSONB)  # {"revenue": "1.2B", "profit": "300M"}
    
    # Metadata
    metadata_json = Column(JSONB)
    processing_errors = Column(Text)
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow, index=True)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    company = relationship("Company", back_populates="filings")
    catalysts = relationship("Catalyst", back_populates="filing", cascade="all, delete-orphan")
    embeddings = relationship("DocumentEmbedding", back_populates="filing", cascade="all, delete-orphan")


class Catalyst(Base):
    """Detected catalysts and earning triggers"""
    __tablename__ = 'catalysts'
    __table_args__ = {} if USE_SQLITE else {'schema': 'catalyst'}

    id = Column(Integer, primary_key=True)
    company_id = Column(Integer, ForeignKey('companies.id'), nullable=False, index=True)
    filing_id = Column(Integer, ForeignKey('filings.id'), index=True)
    earnings_call_id = Column(Integer, ForeignKey('earnings_calls.id'), index=True)
    press_release_id = Column(Integer, ForeignKey('press_releases.id'), index=True)
    
    detected_at = Column(DateTime, default=datetime.utcnow, index=True)
    
    # Catalyst classification
    catalyst_type = Column(String(50), nullable=False, index=True)
    catalyst_subtype = Column(String(50), index=True)
    
    # Content
    title = Column(Text, nullable=False)
    description = Column(Text)
    evidence = Column(Text)  # Supporting quotes
    summary = Column(Text)  # AI-generated summary
    
    # Scoring
    sentiment_score = Column(Float, index=True)  # -1 to 1
    confidence_score = Column(Float, index=True)  # 0 to 1
    materiality_score = Column(Float, index=True)  # 0 to 100
    impact_score = Column(Float)  # Estimated financial impact
    
    # Time sensitivity
    is_time_sensitive = Column(Boolean, default=False, index=True)
    event_date = Column(DateTime)  # When the event occurs/occurred
    expiry_date = Column(DateTime)  # When catalyst becomes irrelevant
    
    # Verification
    verified = Column(Boolean, default=False, index=True)
    verification_source = Column(String(255))
    false_positive = Column(Boolean, default=False)
    
    # Alert tracking
    is_alert_sent = Column(Boolean, default=False, index=True)
    alert_sent_at = Column(DateTime)
    alert_channels = Column(JSON if USE_SQLITE else PG_ARRAY(String))  # ['email', 'slack', 'desktop']
    
    # User interaction
    user_rating = Column(Integer)  # 1-5 stars
    user_notes = Column(Text)
    bookmarked = Column(Boolean, default=False, index=True)
    
    # Metadata
    metadata_json = Column(JSONB)
    llm_model = Column(String(50))  # Which LLM detected this
    detection_method = Column(String(50))  # 'llm', 'rule-based', 'hybrid'
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    company = relationship("Company", back_populates="catalysts")
    filing = relationship("Filing", back_populates="catalysts")
    earnings_call = relationship("EarningsCall", back_populates="catalysts")
    press_release = relationship("PressRelease", back_populates="catalysts")
    alerts = relationship("Alert", back_populates="catalyst", cascade="all, delete-orphan")
    outcomes = relationship("CatalystOutcome", back_populates="catalyst", cascade="all, delete-orphan")


class CatalystOutcome(Base):
    """Track stock performance after catalyst detection for learning"""
    __tablename__ = 'catalyst_outcomes'
    __table_args__ = {} if USE_SQLITE else {'schema': 'catalyst'}

    id = Column(Integer, primary_key=True)
    catalyst_id = Column(Integer, ForeignKey('catalysts.id'), nullable=False, index=True)

    # Price data at detection time
    price_at_detection = Column(Float, nullable=False)
    volume_at_detection = Column(Integer)
    market_cap_at_detection = Column(Integer)

    # Performance tracking (automatically updated)
    price_1d = Column(Float)  # Price after 1 day
    price_3d = Column(Float)  # Price after 3 days
    price_7d = Column(Float)  # Price after 7 days
    price_14d = Column(Float)  # Price after 14 days
    price_30d = Column(Float)  # Price after 30 days
    price_90d = Column(Float)  # Price after 90 days

    # Performance percentages
    return_1d = Column(Float)  # % return after 1 day
    return_3d = Column(Float)
    return_7d = Column(Float)
    return_14d = Column(Float)
    return_30d = Column(Float)
    return_90d = Column(Float)

    # Max drawdown/upside during tracking period
    max_upside_pct = Column(Float)  # Highest gain % during tracking
    max_drawdown_pct = Column(Float)  # Worst loss % during tracking
    max_upside_date = Column(DateTime)  # When max upside occurred
    max_drawdown_date = Column(DateTime)  # When max drawdown occurred

    # Volume analysis
    avg_volume_7d = Column(Integer)  # Average volume in 7 days post-catalyst
    volume_increase_pct = Column(Float)  # % increase vs pre-catalyst average

    # Tracking status
    tracking_complete = Column(Boolean, default=False, index=True)
    last_updated = Column(DateTime, default=datetime.utcnow, index=True)
    next_update_due = Column(DateTime, index=True)  # When to update next

    # Outcome classification (learned after tracking)
    outcome_label = Column(String(20), index=True)  # 'success', 'failure', 'neutral', 'volatile'
    outcome_confidence = Column(Float)  # How confident in the label

    # Sector comparison
    sector_return_1d = Column(Float)  # How sector ETF performed
    sector_return_7d = Column(Float)
    sector_return_30d = Column(Float)
    relative_performance_7d = Column(Float)  # Stock return - sector return
    relative_performance_30d = Column(Float)

    # Metadata
    metadata_json = Column(JSONB)
    tracking_errors = Column(Text)  # Any errors during tracking

    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    catalyst = relationship("Catalyst", back_populates="outcomes")


class EarningsCall(Base):
    """Earnings call transcripts"""
    __tablename__ = 'earnings_calls'
    __table_args__ = {} if USE_SQLITE else {'schema': 'catalyst'}

    id = Column(Integer, primary_key=True)
    company_id = Column(Integer, ForeignKey('companies.id'), nullable=False, index=True)
    
    call_date = Column(DateTime, nullable=False, index=True)
    quarter = Column(String(10))  # Q1 2024, Q2 2024
    fiscal_year = Column(Integer, index=True)
    fiscal_quarter = Column(Integer)
    
    # Content
    transcript_url = Column(Text)
    transcript_text = Column(Text)
    prepared_remarks = Column(Text)
    qa_session = Column(Text)
    
    # Summary
    summary = Column(Text)
    key_points = Column(JSONB)  # {"revenue": {...}, "guidance": {...}}
    highlights = Column(JSON if USE_SQLITE else PG_ARRAY(String))
    lowlights = Column(JSON if USE_SQLITE else PG_ARRAY(String))
    
    # Sentiment
    sentiment_score = Column(Float)
    sentiment_label = Column(String(20))
    management_tone = Column(String(20))  # confident, cautious, defensive
    
    # Guidance
    guidance_provided = Column(Boolean, default=False)
    guidance_details = Column(JSONB)
    guidance_change = Column(String(20))  # raised, lowered, maintained
    
    # Metadata
    processed = Column(Boolean, default=False, index=True)
    source = Column(String(50))
    metadata_json = Column(JSONB)
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    company = relationship("Company", back_populates="earnings_calls")
    catalysts = relationship("Catalyst", back_populates="earnings_call")


class PressRelease(Base):
    """Press releases and company announcements"""
    __tablename__ = 'press_releases'
    __table_args__ = {} if USE_SQLITE else {'schema': 'catalyst'}

    id = Column(Integer, primary_key=True)
    company_id = Column(Integer, ForeignKey('companies.id'), nullable=True, index=True)
    
    published_at = Column(DateTime, nullable=False, index=True)
    title = Column(Text, nullable=False)
    content = Column(Text)
    summary = Column(Text)
    
    # Source
    source_url = Column(Text)
    source_name = Column(String(100))
    
    # Classification
    category = Column(String(50), index=True)  # product, financial, corporate
    tags = Column(JSON if USE_SQLITE else PG_ARRAY(String))
    
    # Sentiment
    sentiment_score = Column(Float)
    sentiment_label = Column(String(20))
    
    # Processing
    processed = Column(Boolean, default=False, index=True)
    metadata_json = Column(JSONB)
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    company = relationship("Company", back_populates="press_releases")
    catalysts = relationship("Catalyst", back_populates="press_release")


class DocumentEmbedding(Base):
    """Vector embeddings for semantic search"""
    __tablename__ = 'document_embeddings'
    __table_args__ = {} if USE_SQLITE else {'schema': 'catalyst'}

    id = Column(Integer, primary_key=True)
    filing_id = Column(Integer, ForeignKey('filings.id'), index=True)
    
    # Embedding data (stored in Weaviate, this is just metadata)
    weaviate_id = Column(String(100), unique=True, index=True)
    embedding_model = Column(String(50))  # 'sentence-transformers/all-mpnet-base-v2'
    chunk_index = Column(Integer)  # Which chunk of the document
    chunk_text = Column(Text)  # The actual text chunk
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)

    # Relationships
    filing = relationship("Filing", back_populates="embeddings")


class JobRun(Base):
    """Job execution tracking"""
    __tablename__ = 'job_runs'
    __table_args__ = {} if USE_SQLITE else {'schema': 'catalyst'}

    id = Column(Integer, primary_key=True)
    job_name = Column(String(100), nullable=False, index=True)
    job_type = Column(String(50), index=True)  # collection, analysis, monitoring
    
    started_at = Column(DateTime, default=datetime.utcnow, index=True)
    completed_at = Column(DateTime)
    duration_seconds = Column(Float)
    
    status = Column(String(20), nullable=False, index=True)  # running, completed, failed
    
    # Metrics
    records_processed = Column(Integer, default=0)
    records_created = Column(Integer, default=0)
    records_updated = Column(Integer, default=0)
    records_failed = Column(Integer, default=0)
    
    # Error handling
    error_message = Column(Text)
    error_traceback = Column(Text)
    
    # Metadata
    metadata_json = Column(JSONB)
    prefect_flow_run_id = Column(String(100))  # If using Prefect
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)


class Alert(Base):
    """Alert delivery tracking"""
    __tablename__ = 'alerts'
    __table_args__ = {} if USE_SQLITE else {'schema': 'catalyst'}

    id = Column(Integer, primary_key=True)
    catalyst_id = Column(Integer, ForeignKey('catalysts.id'), index=True)
    
    sent_at = Column(DateTime, default=datetime.utcnow, index=True)
    channel = Column(String(50), nullable=False, index=True)  # email, slack, desktop, sms
    recipient = Column(String(255))
    
    # Status
    status = Column(String(20), nullable=False, index=True)  # sent, failed, pending, delivered
    delivery_confirmed = Column(Boolean, default=False)
    delivered_at = Column(DateTime)
    
    # Content
    subject = Column(Text)
    body = Column(Text)
    
    # Error handling
    error_message = Column(Text)
    retry_count = Column(Integer, default=0)
    
    # Metadata
    metadata_json = Column(JSONB)

    # Relationships
    catalyst = relationship("Catalyst", back_populates="alerts")


class WatchlistItem(Base):
    """User watchlists"""
    __tablename__ = 'watchlist_items'
    __table_args__ = {} if USE_SQLITE else {'schema': 'catalyst'}

    id = Column(Integer, primary_key=True)
    company_id = Column(Integer, ForeignKey('companies.id'), nullable=False, index=True)
    
    watchlist_name = Column(String(100), default='default', index=True)
    priority = Column(Integer, default=0)  # Higher = more important
    notes = Column(Text)
    
    # Alert preferences
    alert_on_catalysts = Column(Boolean, default=True)
    alert_threshold = Column(Float, default=70)  # Min materiality score
    alert_channels = Column(JSON if USE_SQLITE else PG_ARRAY(String))
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    company = relationship("Company", back_populates="watchlists")


class FinancialMetrics(Base):
    """Company financial metrics extracted from filings"""
    __tablename__ = 'financial_metrics'
    __table_args__ = {} if USE_SQLITE else {'schema': 'catalyst'}

    id = Column(Integer, primary_key=True)
    company_id = Column(Integer, ForeignKey('companies.id'), nullable=False, index=True)
    filing_id = Column(Integer, ForeignKey('filings.id'), index=True)

    # Period information
    period_end_date = Column(DateTime, nullable=False, index=True)
    fiscal_year = Column(Integer, index=True)
    fiscal_quarter = Column(Integer, index=True)  # 1, 2, 3, 4 (or NULL for annual)
    period_type = Column(String(20), index=True)  # quarterly, annual, ttm

    # Income Statement
    revenue = Column(Float)  # Total revenue/sales
    cost_of_revenue = Column(Float)
    gross_profit = Column(Float)
    operating_expenses = Column(Float)
    operating_income = Column(Float)
    net_income = Column(Float)
    eps_basic = Column(Float)  # Earnings per share (basic)
    eps_diluted = Column(Float)  # Earnings per share (diluted)

    # Margins (calculated as percentages)
    gross_margin = Column(Float)  # Gross profit / Revenue
    operating_margin = Column(Float)  # Operating income / Revenue
    net_margin = Column(Float)  # Net income / Revenue

    # Balance Sheet
    total_assets = Column(Float)
    current_assets = Column(Float)
    cash_and_equivalents = Column(Float)
    total_liabilities = Column(Float)
    current_liabilities = Column(Float)
    total_debt = Column(Float)
    shareholders_equity = Column(Float)

    # Cash Flow Statement
    operating_cash_flow = Column(Float)
    investing_cash_flow = Column(Float)
    financing_cash_flow = Column(Float)
    free_cash_flow = Column(Float)  # Operating CF - Capex
    capex = Column(Float)  # Capital expenditures

    # Key Metrics
    shares_outstanding = Column(Float)
    shares_outstanding_diluted = Column(Float)

    # R&D and SG&A
    research_development = Column(Float)
    selling_general_admin = Column(Float)

    # Growth Rates (calculated, stored for performance)
    revenue_growth_yoy = Column(Float)  # Year-over-year
    revenue_growth_qoq = Column(Float)  # Quarter-over-quarter
    earnings_growth_yoy = Column(Float)
    earnings_growth_qoq = Column(Float)

    # Metadata
    currency = Column(String(10), default='USD')
    source_document = Column(String(50))  # 10-K, 10-Q, etc.
    extraction_method = Column(String(50))  # xbrl, llm, manual
    confidence_score = Column(Float)  # 0-1, how confident in extraction
    metadata_json = Column(JSONB)

    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    company = relationship("Company", backref="financial_metrics")
    filing = relationship("Filing", backref="financial_metrics")


class Configuration(Base):
    """System configuration"""
    __tablename__ = 'configuration'
    __table_args__ = {} if USE_SQLITE else {'schema': 'catalyst'}

    id = Column(Integer, primary_key=True)
    key = Column(String(100), unique=True, nullable=False, index=True)
    value = Column(Text)
    value_type = Column(String(20))  # string, int, float, boolean, json
    description = Column(Text)
    category = Column(String(50), index=True)

    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


# Database connection manager
class DatabaseManager:
    """Database manager supporting both PostgreSQL (production) and SQLite (local)"""

    def __init__(self, connection_string: str = None, use_sqlite: bool = None):
        """
        Initialize database connection

        Args:
            connection_string: Optional connection string
            use_sqlite: Force SQLite (True) or PostgreSQL (False). Auto-detect if None.
        """
        if connection_string is None:
            # Auto-detect: use SQLite if no PostgreSQL config
            if use_sqlite is None:
                use_sqlite = os.getenv('POSTGRES_HOST') is None

            if use_sqlite:
                # SQLite for local operation
                db_path = os.getenv('SQLITE_DB_PATH', 'data/catalyst_detector.db')
                os.makedirs(os.path.dirname(db_path), exist_ok=True)
                connection_string = f'sqlite:///{db_path}'
                self.is_sqlite = True
                print(f"Using SQLite database: {db_path}")
            else:
                # PostgreSQL for production
                host = os.getenv('POSTGRES_HOST', 'localhost')
                port = os.getenv('POSTGRES_PORT', '5432')
                database = os.getenv('POSTGRES_DB', 'catalyst_detector')
                user = os.getenv('POSTGRES_USER', 'catalyst_user')
                password = os.getenv('POSTGRES_PASSWORD', 'changeme')
                connection_string = f'postgresql://{user}:{password}@{host}:{port}/{database}'
                self.is_sqlite = False
        else:
            self.is_sqlite = 'sqlite' in connection_string

        # Create engine with appropriate settings
        if self.is_sqlite:
            self.engine = create_engine(
                connection_string,
                echo=False,
                connect_args={'check_same_thread': False},  # SQLite specific
                pool_size=10,  # Connection pool for SQLite
                max_overflow=20,
                pool_pre_ping=True
            )
        else:
            self.engine = create_engine(
                connection_string,
                pool_size=20,
                max_overflow=40,
                pool_pre_ping=True,
                pool_recycle=3600,
                echo=False
            )

        self.SessionLocal = sessionmaker(
            autocommit=False,
            autoflush=False,
            bind=self.engine
        )

    def create_tables(self):
        """Create all tables"""
        Base.metadata.create_all(bind=self.engine)
        print("✅ Database tables created successfully")

    def get_session(self):
        """Get a new database session"""
        return self.SessionLocal()

    def close(self):
        """Close all connections"""
        self.engine.dispose()


# Global database instance
db = DatabaseManager()


if __name__ == "__main__":
    print("Creating production database schema...")
    db.create_tables()
    print("✅ Complete!")
