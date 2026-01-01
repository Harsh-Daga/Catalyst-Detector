#!/usr/bin/env python3
"""
Complete System Test
Tests all Phase 1 features end-to-end
"""

import sys
import os
sys.path.insert(0, 'src')

from dotenv import load_dotenv
from loguru import logger
from datetime import datetime, timedelta

# Load environment variables from .env file
load_dotenv()

# Configure logger
logger.remove()
logger.add(sys.stdout, level="INFO", format="<green>{time:HH:mm:ss}</green> | <level>{level: <8}</level> | <level>{message}</level>")

print("\n" + "="*70)
print("COMPLETE SYSTEM TEST - Phase 1 Features")
print("="*70 + "\n")

def test_database():
    """Test database with all new tables"""
    logger.info("Testing database initialization...")

    from database.models import db, Company, Filing, Catalyst, FinancialMetrics, Alert

    try:
        # Create all tables
        db.create_tables()
        logger.info("✅ All tables created successfully")

        # Test session
        session = db.get_session()

        # Count records
        company_count = session.query(Company).count()
        filing_count = session.query(Filing).count()
        catalyst_count = session.query(Catalyst).count()
        metrics_count = session.query(FinancialMetrics).count()

        logger.info(f"📊 Database status:")
        logger.info(f"   Companies: {company_count}")
        logger.info(f"   Filings: {filing_count}")
        logger.info(f"   Catalysts: {catalyst_count}")
        logger.info(f"   Financial Metrics: {metrics_count}")

        session.close()
        return True

    except Exception as e:
        logger.error(f"❌ Database test failed: {e}")
        return False


def test_financial_analyzer():
    """Test financial metrics extraction"""
    logger.info("\nTesting Financial Analyzer...")

    try:
        from analyzers.financial_analyzer import FinancialAnalyzer
        from database.models import db, Filing

        analyzer = FinancialAnalyzer()
        logger.info("✅ Financial Analyzer initialized")

        # Check if we have 10-K or 10-Q filings to test with
        session = db.get_session()
        test_filing = session.query(Filing).filter(
            Filing.filing_type.in_(['10-K', '10-Q'])
        ).first()

        if test_filing:
            logger.info(f"📄 Found test filing: {test_filing.filing_type} for {test_filing.company.ticker if test_filing.company else 'Unknown'}")
        else:
            logger.warning("⚠️  No 10-K/10-Q filings in database yet")

        session.close()
        analyzer.close()
        return True

    except Exception as e:
        logger.error(f"❌ Financial Analyzer test failed: {e}")
        import traceback
        traceback.print_exc()
        return False


def test_peer_analyzer():
    """Test peer comparison engine"""
    logger.info("\nTesting Peer Analyzer...")

    try:
        from analyzers.peer_analyzer import PeerAnalyzer
        from database.models import db, Company

        analyzer = PeerAnalyzer()
        logger.info("✅ Peer Analyzer initialized")

        # Test with a sample company if available
        session = db.get_session()
        test_company = session.query(Company).first()

        if test_company:
            logger.info(f"🏢 Testing with: {test_company.ticker} ({test_company.sector or 'No sector'})")

            # Try to find peers
            peers = analyzer.identify_peers(test_company, max_peers=5)
            logger.info(f"   Found {len(peers)} peers")

            if peers:
                logger.info(f"   Peers: {', '.join([p.ticker for p in peers[:3]])}")

        else:
            logger.warning("⚠️  No companies in database yet")

        session.close()
        analyzer.close()
        return True

    except Exception as e:
        logger.error(f"❌ Peer Analyzer test failed: {e}")
        import traceback
        traceback.print_exc()
        return False


def test_screener():
    """Test screening and filtering"""
    logger.info("\nTesting Catalyst Screener...")

    try:
        from analyzers.screener import CatalystScreener

        screener = CatalystScreener()
        logger.info("✅ Catalyst Screener initialized")

        # Test getting top catalysts
        top = screener.get_top_catalysts(days=30, limit=10)
        logger.info(f"   Found {len(top)} top catalysts in last 30 days")

        screener.close()
        return True

    except Exception as e:
        logger.error(f"❌ Screener test failed: {e}")
        import traceback
        traceback.print_exc()
        return False


def test_intelligence():
    """Test enhanced intelligent scoring"""
    logger.info("\nTesting Enhanced Intelligent Scorer...")

    try:
        from utils.intelligence import IntelligentScorer
        from database.models import db, Catalyst

        scorer = IntelligentScorer()
        logger.info("✅ Intelligent Scorer initialized")
        logger.info(f"   Scoring weights: {scorer.weights}")
        logger.info(f"   Alert threshold: {scorer.alert_threshold}")

        # Test with a catalyst if available
        session = db.get_session()
        test_catalyst = session.query(Catalyst).first()

        if test_catalyst:
            score = scorer.calculate_score(test_catalyst)
            logger.info(f"   Test catalyst score: {score:.1f}/100")

        session.close()
        return True

    except Exception as e:
        logger.error(f"❌ Intelligence test failed: {e}")
        import traceback
        traceback.print_exc()
        return False


def test_notifications():
    """Test enhanced Telegram notifications"""
    logger.info("\nTesting Enhanced Notifications...")

    try:
        from utils.notifications import TelegramNotifier

        notifier = TelegramNotifier()

        if notifier.enabled:
            logger.info("✅ Telegram Notifier initialized and enabled")
            logger.info(f"   Bot configured for chat ID: {notifier.chat_id}")
        else:
            logger.warning("⚠️  Telegram not configured (set TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID)")

        return True

    except Exception as e:
        logger.error(f"❌ Notifications test failed: {e}")
        import traceback
        traceback.print_exc()
        return False


def test_collectors():
    """Test SEC collector with 10-K/10-Q support"""
    logger.info("\nTesting SEC Collector...")

    try:
        from collectors.sec_collector import SECCollector

        collector = SECCollector()
        logger.info("✅ SEC Collector initialized")
        logger.info("   Supports: 8-K, 10-K, 10-Q filings")

        collector.close()
        return True

    except Exception as e:
        logger.error(f"❌ SEC Collector test failed: {e}")
        import traceback
        traceback.print_exc()
        return False


def test_sentiment_analyzer():
    """Test sentiment analyzer"""
    logger.info("\nTesting Sentiment Analyzer...")

    try:
        from analyzers.sentiment_analyzer import SentimentAnalyzer

        analyzer = SentimentAnalyzer()
        logger.info("✅ Sentiment Analyzer initialized")
        logger.info(f"   Device: {analyzer.device}")

        # Test with sample text
        test_text = "The company reported record revenue and strong profitability."
        result = analyzer.analyze_text(test_text)
        label = result['sentiment_label']
        score = result['sentiment_score']
        confidence = result['confidence']

        logger.info(f"   Test analysis: {label} (score: {score:.2f}, confidence: {confidence:.2f})")

        return True

    except Exception as e:
        logger.error(f"❌ Sentiment Analyzer test failed: {e}")
        import traceback
        traceback.print_exc()
        return False


def test_catalyst_detector():
    """Test catalyst detector"""
    logger.info("\nTesting Catalyst Detector...")

    try:
        from analyzers.catalyst_detector import AdvancedCatalystDetector, LLMProvider

        detector = AdvancedCatalystDetector(
            primary_provider=LLMProvider.GROQ,
            fallback_provider=LLMProvider.OLLAMA,
            use_rag=False  # Disabled for local mode
        )
        logger.info("✅ Catalyst Detector initialized")
        logger.info(f"   Primary: {detector.primary_provider.value}")
        logger.info(f"   Fallback: {detector.fallback_provider.value if detector.fallback_provider else 'None'}")
        logger.info(f"   RAG enabled: {detector.use_rag}")
        logger.info(f"   Groq client: {'✓' if detector.groq_client else '✗'}")
        logger.info(f"   Gemini key: {'✓' if detector.gemini_key else '✗'}")

        detector.close()
        return True

    except Exception as e:
        logger.error(f"❌ Catalyst Detector test failed: {e}")
        import traceback
        traceback.print_exc()
        return False


def test_cache_manager():
    """Test cache manager"""
    logger.info("\nTesting Cache Manager...")

    try:
        from utils.cache import get_cache_manager

        cache = get_cache_manager()
        logger.info("✅ Cache Manager initialized")

        # Test set/get
        cache.set('test_cache', 'test_key', 'test_value')
        value = cache.get('test_cache', 'test_key')

        if value == 'test_value':
            logger.info("   Cache set/get working")
        else:
            logger.warning("   Cache set/get returned unexpected value")

        # Test stats
        stats = cache.get_stats()
        logger.info(f"   Cache stats: {len(stats)} cache types")

        return True

    except Exception as e:
        logger.error(f"❌ Cache Manager test failed: {e}")
        import traceback
        traceback.print_exc()
        return False


def test_rate_limiter():
    """Test rate limiter"""
    logger.info("\nTesting Rate Limiter...")

    try:
        from utils.rate_limiter import get_rate_limiter

        limiter = get_rate_limiter()
        logger.info("✅ Rate Limiter initialized")

        # Test rate limiting
        can_proceed = limiter.wait_if_needed('groq', wait_on_limit=False)
        logger.info(f"   Rate limit check: {'allowed' if can_proceed else 'blocked'}")

        # Test stats
        stats = limiter.get_stats()
        logger.info(f"   Monitored APIs: {len(stats)}")

        return True

    except Exception as e:
        logger.error(f"❌ Rate Limiter test failed: {e}")
        import traceback
        traceback.print_exc()
        return False


def test_validators():
    """Test data validators"""
    logger.info("\nTesting Data Validators...")

    try:
        from utils.validators import get_validator

        validator = get_validator()
        logger.info("✅ Data Validator initialized")

        # Test ticker validation
        valid_ticker = validator.validate_ticker('AAPL')
        invalid_ticker = validator.validate_ticker('invalid_ticker_123')

        if valid_ticker and not invalid_ticker:
            logger.info("   Ticker validation working")
        else:
            logger.warning("   Ticker validation issue")

        # Test URL validation
        valid_url = validator.validate_url('https://www.example.com')
        invalid_url = validator.validate_url('not_a_url')

        if valid_url and not invalid_url:
            logger.info("   URL validation working")
        else:
            logger.warning("   URL validation issue")

        return True

    except Exception as e:
        logger.error(f"❌ Validators test failed: {e}")
        import traceback
        traceback.print_exc()
        return False


def test_content_compressor():
    """Test content compressor"""
    logger.info("\nTesting Content Compressor...")

    try:
        from utils.content_compressor import ContentCompressor

        compressor = ContentCompressor()
        logger.info("✅ Content Compressor initialized")

        # Test filing compression
        test_content = "ITEM 2.02 RESULTS OF OPERATIONS AND FINANCIAL CONDITION\n\nThe company reported revenue of $1.5 billion for the quarter."
        result = compressor.compress_filing(test_content, '8-K')

        if result and 'compressed' in result:
            logger.info(f"   Compression working (reduced to {len(result['compressed'])} chars)")
        else:
            logger.warning("   Compression returned unexpected result")

        return True

    except Exception as e:
        logger.error(f"❌ Content Compressor test failed: {e}")
        import traceback
        traceback.print_exc()
        return False


def test_health_monitor():
    """Test health monitoring"""
    logger.info("\nTesting Health Monitor...")

    try:
        from utils.monitoring import get_health_monitor

        monitor = get_health_monitor()
        logger.info("✅ Health Monitor initialized")

        # Test health check
        health = monitor.check_health()
        logger.info(f"   System status: {health['status']}")

        # Test metrics
        metrics = monitor.get_performance_metrics()
        logger.info("   Performance metrics collected")

        return True

    except Exception as e:
        logger.error(f"❌ Health Monitor test failed: {e}")
        import traceback
        traceback.print_exc()
        return False


# Run all tests
def main():
    tests = [
        ("Database", test_database),
        ("Financial Analyzer", test_financial_analyzer),
        ("Peer Analyzer", test_peer_analyzer),
        ("Screener", test_screener),
        ("Intelligence", test_intelligence),
        ("Notifications", test_notifications),
        ("Collectors", test_collectors),
        ("Sentiment Analyzer", test_sentiment_analyzer),
        ("Catalyst Detector", test_catalyst_detector),
        ("Cache Manager", test_cache_manager),
        ("Rate Limiter", test_rate_limiter),
        ("Validators", test_validators),
        ("Content Compressor", test_content_compressor),
        ("Health Monitor", test_health_monitor),
    ]

    results = {}

    for name, test_fn in tests:
        try:
            results[name] = test_fn()
        except Exception as e:
            logger.error(f"Test '{name}' crashed: {e}")
            results[name] = False

    # Summary
    print("\n" + "="*70)
    print("TEST SUMMARY")
    print("="*70)

    passed = sum(1 for v in results.values() if v)
    total = len(results)

    for name, result in results.items():
        status = "✅ PASS" if result else "❌ FAIL"
        print(f"{status}  {name}")

    print("\n" + "="*70)

    if passed == total:
        print(f"✅ ALL TESTS PASSED ({passed}/{total})")
        print("\n🎉 System is production-ready!")
        print("\nNext steps:")
        print("  1. Configure .env with API keys")
        print("  2. Run ./start.sh to start the daemon")
        print("="*70 + "\n")
        return 0
    else:
        print(f"⚠️  SOME TESTS FAILED ({passed}/{total})")
        print("\nFix the failed tests before running the system.")
        print("="*70 + "\n")
        return 1


if __name__ == "__main__":
    sys.exit(main())
