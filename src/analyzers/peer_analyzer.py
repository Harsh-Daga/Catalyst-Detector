"""
Peer Comparison Engine
Identifies industry peers and compares financial metrics
"""

import os
import sys
from typing import Dict, List, Optional, Tuple
from loguru import logger
from sqlalchemy import and_, or_, func

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from database.models import db, Company, FinancialMetrics


class PeerAnalyzer:
    """Compare companies against industry peers"""

    def __init__(self):
        """Initialize peer analyzer"""
        self.session = db.get_session()
        logger.info("Peer Analyzer initialized")

    def identify_peers(
        self,
        company: Company,
        max_peers: int = 10,
        market_cap_tolerance: float = 5.0  # 5x difference
    ) -> List[Company]:
        """
        Identify peer companies based on sector, industry, and size

        Args:
            company: Company to find peers for
            max_peers: Maximum number of peers to return
            market_cap_tolerance: Max market cap ratio (larger/smaller)

        Returns:
            List of peer Company objects
        """
        # Same sector and industry
        query = self.session.query(Company).filter(
            Company.id != company.id,  # Exclude the company itself
            Company.country == company.country,  # Same country
            Company.is_active == True
        )

        # Prefer same industry, fall back to sector
        if company.industry:
            query = query.filter(Company.industry == company.industry)
        elif company.sector:
            query = query.filter(Company.sector == company.sector)
        else:
            # No industry/sector data - can't find peers
            logger.warning(f"No industry/sector data for {company.ticker}")
            return []

        # Filter by market cap (if available)
        if company.market_cap:
            min_cap = company.market_cap / market_cap_tolerance
            max_cap = company.market_cap * market_cap_tolerance

            query = query.filter(
                and_(
                    Company.market_cap >= min_cap,
                    Company.market_cap <= max_cap
                )
            )

        peers = query.limit(max_peers).all()

        logger.info(f"Found {len(peers)} peers for {company.ticker} in {company.industry or company.sector}")
        return peers

    def compare_growth(
        self,
        company_id: int,
        peer_ids: List[int] = None,
        periods: int = 4
    ) -> Dict:
        """
        Compare revenue and earnings growth against peers

        Args:
            company_id: Company to analyze
            peer_ids: List of peer company IDs (auto-detect if None)
            periods: Number of periods to analyze

        Returns:
            Dictionary with growth comparison
        """
        company = self.session.query(Company).get(company_id)
        if not company:
            return {}

        # Auto-detect peers if not provided
        if not peer_ids:
            peers = self.identify_peers(company)
            peer_ids = [p.id for p in peers]

        if not peer_ids:
            return {'error': 'No peers found'}

        # Get latest metrics for company
        company_metrics = self.session.query(FinancialMetrics).filter(
            FinancialMetrics.company_id == company_id
        ).order_by(
            FinancialMetrics.period_end_date.desc()
        ).limit(periods).all()

        if not company_metrics:
            return {'error': 'No financial metrics for company'}

        latest = company_metrics[0]

        # Get peer metrics for same period type
        peer_metrics = self.session.query(FinancialMetrics).filter(
            FinancialMetrics.company_id.in_(peer_ids),
            FinancialMetrics.period_type == latest.period_type
        ).order_by(
            FinancialMetrics.period_end_date.desc()
        ).all()

        # Calculate peer averages
        peer_revenue_growth = [
            m.revenue_growth_yoy for m in peer_metrics
            if m.revenue_growth_yoy is not None
        ]
        peer_earnings_growth = [
            m.earnings_growth_yoy for m in peer_metrics
            if m.earnings_growth_yoy is not None
        ]

        peer_avg_revenue_growth = sum(peer_revenue_growth) / len(peer_revenue_growth) if peer_revenue_growth else None
        peer_avg_earnings_growth = sum(peer_earnings_growth) / len(peer_earnings_growth) if peer_earnings_growth else None

        # Compare company to peer average
        comparison = {
            'company': {
                'ticker': company.ticker,
                'name': company.name,
                'revenue_growth_yoy': latest.revenue_growth_yoy,
                'earnings_growth_yoy': latest.earnings_growth_yoy,
                'gross_margin': latest.gross_margin,
                'net_margin': latest.net_margin,
            },
            'peer_average': {
                'revenue_growth_yoy': peer_avg_revenue_growth,
                'earnings_growth_yoy': peer_avg_earnings_growth,
            },
            'vs_peers': {},
            'peers_analyzed': len(set(m.company_id for m in peer_metrics))
        }

        # Calculate relative performance
        if latest.revenue_growth_yoy is not None and peer_avg_revenue_growth is not None:
            comparison['vs_peers']['revenue_growth_delta'] = latest.revenue_growth_yoy - peer_avg_revenue_growth

            # Is it an outlier? (>2 std deviations)
            import statistics
            if len(peer_revenue_growth) >= 3:
                std_dev = statistics.stdev(peer_revenue_growth)
                comparison['vs_peers']['revenue_growth_zscore'] = (
                    (latest.revenue_growth_yoy - peer_avg_revenue_growth) / std_dev
                    if std_dev > 0 else 0
                )

        if latest.earnings_growth_yoy is not None and peer_avg_earnings_growth is not None:
            comparison['vs_peers']['earnings_growth_delta'] = latest.earnings_growth_yoy - peer_avg_earnings_growth

        return comparison

    def compare_margins(
        self,
        company_id: int,
        peer_ids: List[int] = None
    ) -> Dict:
        """
        Compare profit margins against peers

        Args:
            company_id: Company to analyze
            peer_ids: List of peer company IDs (auto-detect if None)

        Returns:
            Dictionary with margin comparison
        """
        company = self.session.query(Company).get(company_id)
        if not company:
            return {}

        # Auto-detect peers
        if not peer_ids:
            peers = self.identify_peers(company)
            peer_ids = [p.id for p in peers]

        if not peer_ids:
            return {'error': 'No peers found'}

        # Get latest metrics
        company_metrics = self.session.query(FinancialMetrics).filter(
            FinancialMetrics.company_id == company_id
        ).order_by(
            FinancialMetrics.period_end_date.desc()
        ).first()

        if not company_metrics:
            return {'error': 'No financial metrics'}

        # Get peer metrics
        peer_metrics = self.session.query(FinancialMetrics).filter(
            FinancialMetrics.company_id.in_(peer_ids)
        ).order_by(
            FinancialMetrics.period_end_date.desc()
        ).all()

        # Calculate peer averages
        peer_gross_margins = [m.gross_margin for m in peer_metrics if m.gross_margin is not None]
        peer_operating_margins = [m.operating_margin for m in peer_metrics if m.operating_margin is not None]
        peer_net_margins = [m.net_margin for m in peer_metrics if m.net_margin is not None]

        comparison = {
            'company': {
                'ticker': company.ticker,
                'gross_margin': company_metrics.gross_margin,
                'operating_margin': company_metrics.operating_margin,
                'net_margin': company_metrics.net_margin,
            },
            'peer_average': {
                'gross_margin': sum(peer_gross_margins) / len(peer_gross_margins) if peer_gross_margins else None,
                'operating_margin': sum(peer_operating_margins) / len(peer_operating_margins) if peer_operating_margins else None,
                'net_margin': sum(peer_net_margins) / len(peer_net_margins) if peer_net_margins else None,
            },
            'vs_peers': {},
            'peers_analyzed': len(peer_metrics)
        }

        # Calculate deltas
        if company_metrics.gross_margin and comparison['peer_average']['gross_margin']:
            comparison['vs_peers']['gross_margin_delta'] = (
                company_metrics.gross_margin - comparison['peer_average']['gross_margin']
            )

        if company_metrics.operating_margin and comparison['peer_average']['operating_margin']:
            comparison['vs_peers']['operating_margin_delta'] = (
                company_metrics.operating_margin - comparison['peer_average']['operating_margin']
            )

        if company_metrics.net_margin and comparison['peer_average']['net_margin']:
            comparison['vs_peers']['net_margin_delta'] = (
                company_metrics.net_margin - comparison['peer_average']['net_margin']
            )

        return comparison

    def is_outperformer(
        self,
        company_id: int,
        threshold_percentile: float = 75.0
    ) -> Dict:
        """
        Determine if company is outperforming its peers

        Args:
            company_id: Company to analyze
            threshold_percentile: Percentile threshold for outperformance

        Returns:
            Dictionary with outperformance analysis
        """
        growth = self.compare_growth(company_id)
        margins = self.compare_margins(company_id)

        if 'error' in growth or 'error' in margins:
            return {'is_outperformer': False, 'reason': 'insufficient_data'}

        signals = []

        # Check revenue growth
        if growth.get('vs_peers', {}).get('revenue_growth_delta'):
            if growth['vs_peers']['revenue_growth_delta'] > 10:  # 10% better than peers
                signals.append('revenue_growth')

        # Check earnings growth
        if growth.get('vs_peers', {}).get('earnings_growth_delta'):
            if growth['vs_peers']['earnings_growth_delta'] > 10:
                signals.append('earnings_growth')

        # Check margin expansion
        if margins.get('vs_peers', {}).get('gross_margin_delta'):
            if margins['vs_peers']['gross_margin_delta'] > 5:  # 5% better margins
                signals.append('margin_expansion')

        # Need at least 2 signals to be considered outperformer
        is_outperformer = len(signals) >= 2

        return {
            'is_outperformer': is_outperformer,
            'signals': signals,
            'growth_comparison': growth,
            'margin_comparison': margins,
            'confidence': len(signals) / 3  # 0-1 scale based on number of signals
        }

    def generate_peer_context(
        self,
        company_id: int
    ) -> str:
        """
        Generate human-readable peer comparison context

        Args:
            company_id: Company to analyze

        Returns:
            String description of peer comparison
        """
        company = self.session.query(Company).get(company_id)
        if not company:
            return ""

        outperformance = self.is_outperformer(company_id)

        if outperformance['is_outperformer']:
            growth = outperformance.get('growth_comparison', {})
            margins = outperformance.get('margin_comparison', {})

            context_parts = []

            # Revenue growth
            if growth.get('vs_peers', {}).get('revenue_growth_delta'):
                delta = growth['vs_peers']['revenue_growth_delta']
                context_parts.append(
                    f"Growing {abs(delta):.1f}% faster than industry average"
                )

            # Margins
            if margins.get('vs_peers', {}).get('gross_margin_delta'):
                delta = margins['vs_peers']['gross_margin_delta']
                context_parts.append(
                    f"{abs(delta):.1f}% higher margins than peers"
                )

            if context_parts:
                return "🏆 OUTPERFORMER: " + ", ".join(context_parts)

        return ""

    def close(self):
        """Close database session"""
        self.session.close()


if __name__ == "__main__":
    # Test the analyzer
    logger.add("data/logs/peer_analyzer.log", rotation="10 MB")

    db.create_tables()
    analyzer = PeerAnalyzer()

    try:
        # Find a company with metrics
        session = db.get_session()
        company = session.query(Company).join(FinancialMetrics).first()

        if company:
            print(f"\nAnalyzing {company.ticker} ({company.name})...")

            # Find peers
            peers = analyzer.identify_peers(company)
            print(f"\nPeers: {', '.join([p.ticker for p in peers])}")

            # Compare growth
            growth = analyzer.compare_growth(company.id)
            print(f"\nGrowth vs Peers:")
            print(f"  Revenue Growth: {growth.get('company', {}).get('revenue_growth_yoy'):.1f}% " if growth.get('company', {}).get('revenue_growth_yoy') else "  Revenue Growth: N/A")
            print(f"  Peer Average: {growth.get('peer_average', {}).get('revenue_growth_yoy'):.1f}%" if growth.get('peer_average', {}).get('revenue_growth_yoy') else "  Peer Average: N/A")

            # Outperformer?
            outperformer = analyzer.is_outperformer(company.id)
            print(f"\nOutperformer: {outperformer['is_outperformer']}")
            print(f"Signals: {outperformer['signals']}")

            # Context
            context = analyzer.generate_peer_context(company.id)
            print(f"\nContext: {context}")

        else:
            print("No companies with financial metrics found")

    finally:
        analyzer.close()
