# Architecture Documentation

## System Overview

Catalyst Detector is an autonomous system for detecting high-impact investment catalysts from financial documents using advanced NLP and comprehensive market data enrichment.

## 📐 High-Level Architecture

```
┌──────────────────────────────────────────────────────────────┐
│                      AUTONOMOUS DAEMON                       │
│                                                              │
│  ┌─────────────────────────────────────────────────────┐     │
│  │              DATA COLLECTION LAYER                  │     │
│  │  ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌────────┐  │     │
│  │  │   SEC    │ │ Earnings │ │  Press   │ │ Form 4 │  │     │
│  │  │ Filings  │ │  Calls   │ │ Releases │ │Insider │  │     │
│  │  └──────────┘ └──────────┘ └──────────┘ └────────┘  │     │
│  └─────────────────────────────────────────────────────┘     │
│                        │                                     │
│  ┌─────────────────────▼──────────────────────────────┐      │
│  │            NLP & ANALYSIS LAYER                    │      │
│  │  ┌──────────┐ ┌──────────┐ ┌──────────────────┐    │      │
│  │  │ FinBERT  │ │   LLM    │ │  Catalyst        │    │      │
│  │  │Sentiment │ │ Analysis │ │  Extraction      │    │      │
│  │  └──────────┘ └──────────┘ └──────────────────┘    │      │
│  └────────────────────────────────────────────────────┘      │
│                        │                                     │
│  ┌─────────────────────▼──────────────────────────────┐      │
│  │         INTELLIGENCE & FILTERING LAYER             │      │
│  │  ┌──────────┐ ┌──────────┐ ┌──────────────────┐    │      │
│  │  │ Quality  │ │Sentiment │ │     Scoring      │    │      │
│  │  │  Filter  │ │  Filter  │ │     Engine       │    │      │
│  │  └──────────┘ └──────────┘ └──────────────────┘    │      │
│  └────────────────────────────────────────────────────┘      │
│                        │                                     │
│  ┌─────────────────────▼──────────────────────────────┐      │
│  │          DATA ENRICHMENT LAYER (10+ Sources)       │      │
│  │  ┌──────────┐ ┌──────────┐ ┌──────────────────┐    │      │
│  │  │Technical │ │ Analysts │ │  Institutional   │    │      │
│  │  │TA-Lib    │ │   FMP    │ │    13F/yfinance  │    │      │
│  │  └──────────┘ └──────────┘ └──────────────────┘    │      │
│  │  ┌──────────┐ ┌──────────┐ ┌──────────────────┐    │      │
│  │  │Sentiment │ │  Volume  │ │     Sector       │    │      │
│  │  │Multi-Src │ │ Analysis │ │    Rotation      │    │      │
│  │  └──────────┘ └──────────┘ └──────────────────┘    │      │
│  └────────────────────────────────────────────────────┘      │
│                        │                                     │
│  ┌─────────────────────▼──────────────────────────────┐      │
│  │             OUTPUT & TRACKING LAYER                │      │
│  │  ┌──────────┐ ┌──────────┐ ┌──────────────────┐    │      │
│  │  │Telegram  │ │ Outcome  │ │     Database     │    │      │
│  │  │  Alert   │ │Tracking  │ │   (SQLAlchemy)   │    │      │
│  │  └──────────┘ └──────────┘ └──────────────────┘    │      │
│  └────────────────────────────────────────────────────┘      │
└──────────────────────────────────────────────────────────────┘
```

## 🗂️ Component Details

### 1. Data Collection Layer

**SEC EDGAR Collector** (`collectors/sec_collector.py`)
- Fetches 8-K, 10-K, 10-Q, Form 4 filings
- Rate limiting: 10 requests/second (SEC requirement)
- User-Agent compliance
- Accession number tracking for deduplication

**Earnings Call Collector** (`collectors/earnings_collector.py`)
- Retrieves earnings call transcripts
- Parses prepared remarks and Q&A separately
- Extracts guidance and management tone

**Form 4 Collector** (`collectors/form4_collector.py`)
- Insider trading activity
- Buy/sell transaction parsing
- Beneficial ownership tracking

### 2. NLP & Analysis Layer

**FinBERT Sentiment** (`analyzers/sentiment_analyzer.py`)
- Pre-trained on financial data
- Outputs: Positive/Negative/Neutral + confidence
- GPU/MPS acceleration support

**LLM Catalyst Detector** (`analyzers/catalyst_detector.py`)
- Multi-LLM support with fallback chain
- Structured output parsing (JSON)
- Prompt engineering for catalyst extraction
- Caching for efficiency

**Content Compression** (`utils/content_compressor.py`)
- Reduces filing size for LLM context limits
- Keyword extraction (TF-IDF)
- Section prioritization
- Maintains critical information

### 3. Intelligence & Filtering

**Intelligent Scorer** (`utils/intelligence.py`)
- Multi-dimensional scoring:
  - Materiality (35%)
  - Novelty (15%)
  - Timing (10%)
  - Confidence (10%)
  - Sector Momentum (10%)
  - Quantitative Impact (15%)
  - Peer Comparison (5%)

**Quality Filters**
- Spam detection (class action lawsuits)
- Materiality thresholds ($10M+ deals)
- Market cap filters ($50M+ companies)
- Low-quality keyword rejection

**Sentiment Filter**
- Positive-only alerts
- 35+ negative keyword detection
- 20+ positive keyword validation
- Type-based classification

### 4. Data Enrichment Layer

**Technical Analysis** (`utils/data_enrichment.py`)
- TA-Lib indicators: RSI, MACD, Bollinger Bands
- Support/Resistance calculation
- Breakout detection
- Moving averages (SMA 20, 50)

**Analyst Coverage** (FMP API)
- Price targets + implied upside
- Upgrades/downgrades (30-day window)
- Consensus ratings
- Analyst sentiment aggregation

**Volume Analysis**
- Z-score calculation
- Accumulation/Distribution signals
- OBV-like indicators

**Multi-Source Sentiment**
- StockTwits: Retail trader sentiment
- Reddit: r/wallstreetbets, r/stocks, r/investing
- Marketaux: Professional news aggregation

**Institutional Tracking**
- 13F filing analysis (via edgartools)
- Top 10 holder identification
- Ownership percentage calculation
- Recent position changes

**Sector Rotation** 
- 11 sector ETF tracking (XLK, XLV, etc.)
- 30-day performance ranking
- Hot/Cold sector classification
- Momentum indicators

### 5. Output & Tracking

**Telegram Notifications** (`utils/notifications.py`)
- Rich markdown formatting
- Emoji indicators for quick scanning
- Inline links to resources
- Rate limiting protection

**Outcome Tracking** (`utils/catalyst_outcome_tracker.py`)
- Automatic 90-day tracking
- Price snapshots: 1d, 3d, 7d, 14d, 30d, 90d
- Max upside/drawdown calculation
- Volume analysis
- Sector-relative performance
- ML classification: success/failure/neutral/volatile

**Database** (`database/models.py`)
- SQLAlchemy ORM
- SQLite (dev) / PostgreSQL (production)
- Models: Company, Filing, Catalyst, CatalystOutcome
- Efficient indexing and relationships

## 🔄 Data Flow

1. **Collection Phase** (Every 60 minutes)
   ```
   Daemon Timer → SEC Collector → Database (Filings)
                → Earnings Collector → Database
                → Form 4 Collector → Database
   ```

2. **Analysis Phase**
   ```
   Unprocessed Filings → Content Compressor → LLM Analysis
                                            → Catalyst Extraction
                                            → FinBERT Sentiment
   ```

3. **Filtering Phase**
   ```
   Raw Catalysts → Sentiment Filter → Quality Filter
                                    → Scoring Engine
                                    → Threshold Check (60+)
   ```

4. **Enrichment Phase**
   ```
   High-Score Catalysts → Technical Analysis (TA-Lib)
                        → Analyst Data (FMP)
                        → Volume Analysis (yfinance)
                        → Sentiment (StockTwits, Reddit)
                        → Institutional (13F)
                        → Sector Rotation (ETFs)
   ```

5. **Output Phase**
   ```
   Enriched Catalyst → Format Alert (Markdown)
                    → Send Telegram
                    → Create Outcome Tracker
                    → Save to Database
   ```

## 📊 Database Schema

```
companies
├── id (PK)
├── ticker (unique)
├── name
├── cik (unique)
├── sector
└── timestamps

filings
├── id (PK)
├── company_id (FK)
├── filing_type (8-K, 10-K, etc.)
├── filing_date
├── content
├── analyzed (boolean)
└── timestamps

catalysts
├── id (PK)
├── company_id (FK)
├── filing_id (FK)
├── catalyst_type
├── title
├── description
├── materiality_score
├── confidence_score
├── is_alert_sent
└── timestamps

catalyst_outcomes
├── id (PK)
├── catalyst_id (FK)
├── price_at_detection
├── price_1d, price_3d, ..., price_90d
├── return_1d, return_3d, ..., return_90d
├── max_upside_pct
├── max_drawdown_pct
├── outcome_label (success/failure/neutral)
└── timestamps
```

## 🔐 Security Considerations

- All API keys in environment variables
- No hardcoded credentials
- .gitignore for sensitive files
- Rate limiting on all external APIs
- User-Agent compliance (SEC EDGAR)
- Input validation and sanitization

## ⚡ Performance Optimizations

- **Caching**: Disk cache for LLM responses
- **Batching**: Parallel filing analysis
- **Compression**: Content reduction for LLMs
- **Indexing**: Database query optimization
- **Connection Pooling**: Reusable HTTP sessions
- **Lazy Loading**: On-demand data enrichment

## 🧪 Testing Strategy

- **Unit Tests**: Individual component testing
- **Integration Tests**: End-to-end flow validation
- **Fixtures**: Mock data for consistent testing
- **Coverage**: Target >80% code coverage
- **CI/CD**: GitHub Actions (planned)

## 🚀 Deployment

**Development**:
```bash
python src/daemon.py
```

**Production** (with process manager):
```bash
# Using systemd
sudo systemctl start catalyst-detector

# Using supervisor
supervisorctl start catalyst-detector
```

**Docker** (planned):
```bash
docker-compose up -d
```
