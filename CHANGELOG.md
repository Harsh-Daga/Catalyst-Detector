# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.0.0] - 2025-01-01

### Added

#### Core Features
- 🤖 Multi-LLM support (Groq, Gemini, Claude Code, Ollama) with intelligent fallback
- 📊 Autonomous daemon for 24/7 catalyst monitoring
- 🔍 Advanced NLP pipeline with FinBERT sentiment analysis
- ⚡ Real-time Telegram alerts with rich formatting

#### Data Collection
- SEC EDGAR integration (8-K, 10-K, 10-Q, Form 4)
- Earnings call transcript analysis
- Press release monitoring
- Insider trading tracking (Form 4)

#### Data Enrichment (10+ Sources)
- 📈 **Technical Analysis**: TA-Lib integration (RSI, MACD, Bollinger Bands)
- 📋 **Analyst Coverage**: Financial Modeling Prep API (price targets, upgrades)
- 📊 **Volume Analysis**: Unusual volume detection, accumulation signals
- 💬 **Retail Sentiment**: StockTwits integration
- 📰 **News Sentiment**: Marketaux multi-source aggregation
- 🏦 **Institutional Tracking**: 13F filings, top holders
- 🔄 **Sector Rotation**: Real-time sector ETF momentum analysis
- 📊 **Market Data**: Yahoo Finance, Finviz integration
- 💭 **Social Sentiment**: Reddit (r/wallstreetbets, r/stocks, r/investing)
- 🔍 **Google Trends**: Search interest tracking

#### Intelligence & Filtering
- Multi-dimensional scoring algorithm (materiality, novelty, timing, etc.)
- Positive-only catalyst filtering (rejects negative catalysts)
- Quality filters (spam, low-materiality, penny stocks)
- Deduplication and rate limiting
- Adaptive threshold scoring (60-75/100)

#### Machine Learning
- 📉 **Outcome Tracking**: Automatic 90-day performance tracking post-catalyst
- 🧠 **Historical Learning**: Similar catalyst matching
- 📊 **Performance Metrics**: Price, volume, sector-relative analysis
- 🎯 **Outcome Classification**: Success/failure/neutral/volatile

#### Database
- SQLAlchemy ORM with SQLite/PostgreSQL support
- Comprehensive data models (Companies, Filings, Catalysts, Outcomes)
- Efficient indexing and querying
- Migration scripts

### Changed
- N/A (initial release)

### Deprecated
- N/A (initial release)

### Removed
- N/A (initial release)

### Fixed
- N/A (initial release)

### Security
- Environment variable configuration for all API keys
- No hardcoded credentials
- .gitignore for sensitive files

---

## [Unreleased]

### Planned Features
- Web dashboard for visualization
- Discord/Slack integration
- Options flow data integration
- Earnings whisper tracking
- Cryptocurrency catalyst detection
- International market support (EU, Asia)
- Custom webhook support
- Advanced backtesting framework

---

[1.0.0]: https://github.com/yourusername/catalyst-detector/releases/tag/v1.0.0
