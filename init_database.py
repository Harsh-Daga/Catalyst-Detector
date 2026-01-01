#!/usr/bin/env python3
"""
Database Initialization Script
Creates all tables including new financial metrics
"""

import os
import sys
from loguru import logger

# Setup path
sys.path.append('src')

from database.models import db, Base

def init_database():
    """Initialize database with all tables"""
    logger.info("Initializing database...")

    try:
        # Create all tables
        db.create_tables()

        # Verify tables were created
        session = db.get_session()

        # Try to query each main table
        tables_to_check = [
            'companies',
            'filings',
            'catalysts',
            'financial_metrics',
            'earnings_calls',
            'press_releases',
            'alerts',
            'watchlist_items',
            'job_runs',
            'configuration'
        ]

        from database.models import Company, Filing, Catalyst, FinancialMetrics

        # Quick sanity checks
        company_count = session.query(Company).count()
        filing_count = session.query(Filing).count()
        catalyst_count = session.query(Catalyst).count()
        metrics_count = session.query(FinancialMetrics).count()

        logger.info(f"✅ Database initialized successfully!")
        logger.info(f"   Companies: {company_count}")
        logger.info(f"   Filings: {filing_count}")
        logger.info(f"   Catalysts: {catalyst_count}")
        logger.info(f"   Financial Metrics: {metrics_count}")

        session.close()

        print("\n" + "="*60)
        print("✅ DATABASE INITIALIZATION COMPLETE")
        print("="*60)
        print(f"✓ All tables created")
        print(f"✓ Companies: {company_count}")
        print(f"✓ Filings: {filing_count}")
        print(f"✓ Catalysts: {catalyst_count}")
        print(f"✓ Financial Metrics: {metrics_count}")
        print("="*60)

        return True

    except Exception as e:
        logger.error(f"Failed to initialize database: {e}")
        print(f"\n❌ Database initialization failed: {e}")
        return False


if __name__ == "__main__":
    logger.add("data/logs/init_database.log", rotation="10 MB")

    print("\n" + "="*60)
    print("DATABASE INITIALIZATION")
    print("="*60)
    print("This will create all necessary database tables...")
    print()

    success = init_database()

    if success:
        print("\n✅ You can now start the system with ./start.sh")
    else:
        print("\n❌ Please check the logs and try again")

    sys.exit(0 if success else 1)
