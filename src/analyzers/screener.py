"""
Catalyst Screening and Filtering
Find top opportunities based on criteria
"""

import os
import sys
from typing import List, Dict, Optional
from datetime import datetime, timedelta
from loguru import logger
from sqlalchemy import and_, or_, func

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from database.models import db, Company, Catalyst, FinancialMetrics
from analyzers.peer_analyzer import PeerAnalyzer


class CatalystScreener:
    """Screen and rank catalysts based on multiple criteria"""

    def __init__(self):
        """Initialize screener"""
        self.session = db.get_session()
        self.peer_analyzer = PeerAnalyzer()
        logger.info("Catalyst Screener initialized")

    def screen_by_sector(
        self,
        sector: str,
        days: int = 7,
        min_score: float = 70.0
    ) -> List[Catalyst]:
        """
        Get catalysts for a specific sector

        Args:
            sector: Sector name (e.g., 'Technology', 'Healthcare')
            days: Days to look back
            min_score: Minimum materiality score

        Returns:
            List of Catalyst objects
        """
        cutoff_date = datetime.utcnow() - timedelta(days=days)

        catalysts = self.session.query(Catalyst).join(Company).filter(
            Company.sector == sector,
            Catalyst.detected_at >= cutoff_date,
            Catalyst.materiality_score >= min_score
        ).order_by(
            Catalyst.materiality_score.desc()
        ).all()

        logger.info(f"Found {len(catalysts)} catalysts in {sector} sector")
        return catalysts

    def screen_by_market_cap(
        self,
        min_cap: float = None,
        max_cap: float = None,
        days: int = 7,
        min_score: float = 70.0
    ) -> List[Catalyst]:
        """
        Get catalysts for companies in a market cap range

        Args:
            min_cap: Minimum market cap (in dollars)
            max_cap: Maximum market cap (in dollars)
            days: Days to look back
            min_score: Minimum materiality score

        Returns:
            List of Catalyst objects
        """
        cutoff_date = datetime.utcnow() - timedelta(days=days)

        query = self.session.query(Catalyst).join(Company).filter(
            Catalyst.detected_at >= cutoff_date,
            Catalyst.materiality_score >= min_score
        )

        if min_cap:
            query = query.filter(Company.market_cap >= min_cap)
        if max_cap:
            query = query.filter(Company.market_cap <= max_cap)

        catalysts = query.order_by(Catalyst.materiality_score.desc()).all()

        logger.info(f"Found {len(catalysts)} catalysts in market cap range")
        return catalysts

    def screen_by_growth(
        self,
        min_revenue_growth: float = None,
        min_earnings_growth: float = None,
        days: int = 7
    ) -> List[Dict]:
        """
        Get catalysts for high-growth companies

        Args:
            min_revenue_growth: Minimum revenue growth YoY (%)
            min_earnings_growth: Minimum earnings growth YoY (%)
            days: Days to look back

        Returns:
            List of dicts with catalyst and financial data
        """
        cutoff_date = datetime.utcnow() - timedelta(days=days)

        # Get companies with recent catalysts AND strong growth
        results = []

        catalysts = self.session.query(Catalyst).filter(
            Catalyst.detected_at >= cutoff_date,
            Catalyst.materiality_score >= 70.0
        ).all()

        for catalyst in catalysts:
            if not catalyst.company_id:
                continue

            # Get latest financial metrics
            metrics = self.session.query(FinancialMetrics).filter(
                FinancialMetrics.company_id == catalyst.company_id
            ).order_by(
                FinancialMetrics.period_end_date.desc()
            ).first()

            if not metrics:
                continue

            # Check growth criteria
            meets_criteria = True

            if min_revenue_growth and (not metrics.revenue_growth_yoy or metrics.revenue_growth_yoy < min_revenue_growth):
                meets_criteria = False

            if min_earnings_growth and (not metrics.earnings_growth_yoy or metrics.earnings_growth_yoy < min_earnings_growth):
                meets_criteria = False

            if meets_criteria:
                results.append({
                    'catalyst': catalyst,
                    'revenue_growth_yoy': metrics.revenue_growth_yoy,
                    'earnings_growth_yoy': metrics.earnings_growth_yoy,
                    'gross_margin': metrics.gross_margin,
                    'net_margin': metrics.net_margin
                })

        # Sort by revenue growth
        results.sort(key=lambda x: x.get('revenue_growth_yoy', 0), reverse=True)

        logger.info(f"Found {len(results)} high-growth catalysts")
        return results

    def get_top_catalysts(
        self,
        days: int = 1,
        limit: int = 10,
        min_score: float = 70.0,
        catalyst_types: List[str] = None
    ) -> List[Dict]:
        """
        Get top catalysts ranked by composite score

        Args:
            days: Days to look back
            limit: Maximum number to return
            min_score: Minimum materiality score
            catalyst_types: Filter by catalyst types

        Returns:
            List of dicts with catalyst and scores
        """
        cutoff_date = datetime.utcnow() - timedelta(days=days)

        query = self.session.query(Catalyst).filter(
            Catalyst.detected_at >= cutoff_date,
            Catalyst.materiality_score >= min_score
        )

        if catalyst_types:
            query = query.filter(Catalyst.catalyst_type.in_(catalyst_types))

        catalysts = query.order_by(
            Catalyst.materiality_score.desc()
        ).limit(limit).all()

        results = []
        for catalyst in catalysts:
            # Get financial context
            financial_score = 50.0
            if catalyst.company_id:
                metrics = self.session.query(FinancialMetrics).filter(
                    FinancialMetrics.company_id == catalyst.company_id
                ).order_by(
                    FinancialMetrics.period_end_date.desc()
                ).first()

                if metrics and metrics.revenue_growth_yoy:
                    financial_score = min(100, 50 + metrics.revenue_growth_yoy)

            results.append({
                'catalyst': catalyst,
                'materiality_score': catalyst.materiality_score,
                'sentiment_score': catalyst.sentiment_score,
                'confidence_score': catalyst.confidence_score,
                'financial_score': financial_score,
                'composite_score': (
                    catalyst.materiality_score * 0.4 +
                    (catalyst.confidence_score or 0.5) * 100 * 0.3 +
                    financial_score * 0.3
                )
            })

        # Re-sort by composite score
        results.sort(key=lambda x: x['composite_score'], reverse=True)

        logger.info(f"Returning top {len(results)} catalysts")
        return results

    def get_outperformers(
        self,
        days: int = 7,
        limit: int = 10
    ) -> List[Dict]:
        """
        Get catalysts for companies outperforming their peers

        Args:
            days: Days to look back
            limit: Maximum number to return

        Returns:
            List of dicts with catalyst and outperformance data
        """
        cutoff_date = datetime.utcnow() - timedelta(days=days)

        catalysts = self.session.query(Catalyst).filter(
            Catalyst.detected_at >= cutoff_date,
            Catalyst.materiality_score >= 70.0
        ).all()

        results = []
        for catalyst in catalysts:
            if not catalyst.company_id:
                continue

            try:
                outperformance = self.peer_analyzer.is_outperformer(catalyst.company_id)

                if outperformance.get('is_outperformer'):
                    results.append({
                        'catalyst': catalyst,
                        'outperformance': outperformance,
                        'signals': outperformance.get('signals', []),
                        'confidence': outperformance.get('confidence', 0)
                    })
            except Exception as e:
                logger.warning(f"Could not analyze outperformance for {catalyst.company_id}: {e}")
                continue

        # Sort by number of signals
        results.sort(key=lambda x: len(x['signals']), reverse=True)

        logger.info(f"Found {len(results)} outperformers")
        return results[:limit]

    def screen_custom(
        self,
        filters: Dict,
        days: int = 7,
        limit: int = 50
    ) -> List[Catalyst]:
        """
        Custom screening with multiple filters

        Args:
            filters: Dict of filter criteria
                {
                    'sectors': ['Technology', 'Healthcare'],
                    'catalyst_types': ['M&A', 'NEW_PRODUCT'],
                    'min_market_cap': 1000000000,  # $1B
                    'max_market_cap': 50000000000,  # $50B
                    'min_revenue_growth': 20,  # 20%
                    'min_materiality_score': 75.0
                }
            days: Days to look back
            limit: Maximum results

        Returns:
            List of Catalyst objects
        """
        cutoff_date = datetime.utcnow() - timedelta(days=days)

        # Start with basic query
        query = self.session.query(Catalyst).join(Company).filter(
            Catalyst.detected_at >= cutoff_date
        )

        # Apply filters
        if 'sectors' in filters and filters['sectors']:
            query = query.filter(Company.sector.in_(filters['sectors']))

        if 'catalyst_types' in filters and filters['catalyst_types']:
            query = query.filter(Catalyst.catalyst_type.in_(filters['catalyst_types']))

        if 'min_market_cap' in filters:
            query = query.filter(Company.market_cap >= filters['min_market_cap'])

        if 'max_market_cap' in filters:
            query = query.filter(Company.market_cap <= filters['max_market_cap'])

        if 'min_materiality_score' in filters:
            query = query.filter(Catalyst.materiality_score >= filters['min_materiality_score'])

        catalysts = query.order_by(Catalyst.materiality_score.desc()).limit(limit).all()

        # Additional filtering for financial metrics
        if 'min_revenue_growth' in filters or 'min_earnings_growth' in filters:
            filtered_catalysts = []

            for catalyst in catalysts:
                if not catalyst.company_id:
                    continue

                metrics = self.session.query(FinancialMetrics).filter(
                    FinancialMetrics.company_id == catalyst.company_id
                ).order_by(
                    FinancialMetrics.period_end_date.desc()
                ).first()

                if not metrics:
                    continue

                if 'min_revenue_growth' in filters:
                    if not metrics.revenue_growth_yoy or metrics.revenue_growth_yoy < filters['min_revenue_growth']:
                        continue

                if 'min_earnings_growth' in filters:
                    if not metrics.earnings_growth_yoy or metrics.earnings_growth_yoy < filters['min_earnings_growth']:
                        continue

                filtered_catalysts.append(catalyst)

            return filtered_catalysts

        return catalysts

    def generate_summary(
        self,
        catalysts: List,
        title: str = "Catalyst Summary"
    ) -> str:
        """
        Generate a text summary of screened catalysts

        Args:
            catalysts: List of catalysts (or dicts with 'catalyst' key)
            title: Summary title

        Returns:
            Formatted text summary
        """
        summary = f"\n{'=' * 60}\n"
        summary += f"{title}\n"
        summary += f"{'=' * 60}\n\n"

        if not catalysts:
            summary += "No catalysts found matching criteria.\n"
            return summary

        for i, item in enumerate(catalysts, 1):
            # Handle both Catalyst objects and dicts
            catalyst = item if isinstance(item, Catalyst) else item.get('catalyst')

            if not catalyst:
                continue

            ticker = catalyst.company.ticker if catalyst.company else 'N/A'
            summary += f"{i}. {ticker} - {catalyst.title}\n"
            summary += f"   Type: {catalyst.catalyst_type} | Score: {catalyst.materiality_score:.0f}/100\n"

            # Add financial data if available
            if isinstance(item, dict):
                if 'revenue_growth_yoy' in item and item['revenue_growth_yoy']:
                    summary += f"   Revenue Growth: {item['revenue_growth_yoy']:.1f}% YoY\n"
                if 'signals' in item:
                    summary += f"   Outperformer Signals: {', '.join(item['signals'])}\n"

            summary += "\n"

        return summary

    def close(self):
        """Close database session"""
        self.session.close()
        self.peer_analyzer.close()


if __name__ == "__main__":
    # Test the screener
    logger.add("data/logs/screener.log", rotation="10 MB")

    db.create_tables()
    screener = CatalystScreener()

    try:
        print("\n🔍 Testing Catalyst Screener\n")

        # Top catalysts today
        print("=" * 60)
        print("TOP 10 CATALYSTS TODAY")
        print("=" * 60)
        top = screener.get_top_catalysts(days=1, limit=10)
        print(screener.generate_summary([item['catalyst'] for item in top], "Top Catalysts"))

        # High-growth companies
        print("\n" + "=" * 60)
        print("HIGH-GROWTH COMPANIES (>20% revenue growth)")
        print("=" * 60)
        growth = screener.screen_by_growth(min_revenue_growth=20, days=30)
        print(screener.generate_summary(growth, "High-Growth Catalysts"))

        # Outperformers
        print("\n" + "=" * 60)
        print("OUTPERFORMERS VS PEERS")
        print("=" * 60)
        outperformers = screener.get_outperformers(days=7, limit=5)
        print(screener.generate_summary(outperformers, "Outperforming Companies"))

    finally:
        screener.close()
