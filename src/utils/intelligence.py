"""
Intelligent Scoring and Learning System
Continuously improves from user feedback
"""

import os
import sys
import json
import hashlib
from typing import Dict, List, Optional, Tuple
from datetime import datetime, timedelta
from collections import defaultdict
import pickle
from loguru import logger

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from database.models import db, Catalyst, Company, Alert, FinancialMetrics
from analyzers.peer_analyzer import PeerAnalyzer

# Catalyst outcome tracking
try:
    from utils.catalyst_outcome_tracker import outcome_tracker
except ImportError:
    logger.warning("Catalyst outcome tracker not available")
    outcome_tracker = None


class IntelligentScorer:
    """Multi-dimensional catalyst scoring with learning"""
    
    def __init__(self):
        self.db_session = db.get_session()
        self.preferences_file = "data/user_preferences.pkl"
        self.load_preferences()

        # Initialize peer analyzer for comparisons
        self.peer_analyzer = PeerAnalyzer()

        # Enhanced weights with emphasis on materiality
        self.weights = {
            'materiality': 0.35,           # Base impact (increased from 0.25)
            'novelty': 0.15,               # How unique
            'timing': 0.10,                # How timely
            'confidence': 0.10,            # AI confidence
            'sector_momentum': 0.10,       # Sector activity
            'quantitative_impact': 0.15,   # Financial impact (increased from 0.10)
            'peer_comparison': 0.05        # vs peers
        }

        # Catalyst type preferences (learned from feedback)
        self.type_preferences = defaultdict(lambda: 1.0)

        # Sector preferences
        self.sector_preferences = defaultdict(lambda: 1.0)

        # Higher threshold for better quality (60-75 range)
        self.alert_threshold = 60.0  # Start at 60 for only high-quality alerts
        self.min_threshold = 60.0  # Never go below this
        self.max_threshold = 75.0  # Can go up to 75 for even stricter filtering

    def load_preferences(self):
        """Load learned preferences from disk"""
        if os.path.exists(self.preferences_file):
            try:
                with open(self.preferences_file, 'rb') as f:
                    data = pickle.load(f)
                    self.type_preferences = data.get('type_preferences', defaultdict(lambda: 1.0))
                    self.sector_preferences = data.get('sector_preferences', defaultdict(lambda: 1.0))
                    # Clamp threshold between min and max
                    loaded_threshold = data.get('alert_threshold', 50.0)
                    self.alert_threshold = max(self.min_threshold, min(self.max_threshold, loaded_threshold))
                    self.weights = data.get('weights', self.weights)
                logger.info(f"Loaded preferences: threshold={self.alert_threshold:.1f}")
            except Exception as e:
                logger.warning(f"Could not load preferences: {e}")
    
    def save_preferences(self):
        """Save learned preferences to disk"""
        os.makedirs(os.path.dirname(self.preferences_file), exist_ok=True)
        
        data = {
            'type_preferences': dict(self.type_preferences),
            'sector_preferences': dict(self.sector_preferences),
            'alert_threshold': self.alert_threshold,
            'weights': self.weights,
            'last_updated': datetime.utcnow()
        }
        
        with open(self.preferences_file, 'wb') as f:
            pickle.dump(data, f)
        
        logger.info("Saved user preferences to disk")
    
    def calculate_score(self, catalyst: Catalyst) -> float:
        """
        Calculate composite score for catalyst with financial metrics

        Returns: 0-100 score
        """
        # 1. Base materiality score
        materiality = catalyst.materiality_score

        # 2. Novelty score
        novelty = self._calculate_novelty(catalyst)

        # 3. Timing score
        timing = self._calculate_timing(catalyst)

        # 4. Confidence score (already 0-1, scale to 0-100)
        confidence = (catalyst.confidence_score or 0.5) * 100

        # 5. Sector momentum
        sector_momentum = self._calculate_sector_momentum(catalyst)

        # 6. Quantitative impact (NEW)
        quantitative_impact = self._calculate_quantitative_impact(catalyst)

        # 7. Peer comparison (NEW)
        peer_comparison = self._calculate_peer_comparison_score(catalyst)

        # Weighted average
        base_score = (
            materiality * self.weights['materiality'] +
            novelty * self.weights['novelty'] +
            timing * self.weights['timing'] +
            confidence * self.weights['confidence'] +
            sector_momentum * self.weights['sector_momentum'] +
            quantitative_impact * self.weights['quantitative_impact'] +
            peer_comparison * self.weights['peer_comparison']
        )

        # Apply learned preferences
        type_multiplier = self.type_preferences.get(catalyst.catalyst_type, 1.0)

        sector = catalyst.company.sector if catalyst.company else 'Unknown'
        sector_multiplier = self.sector_preferences.get(sector, 1.0)

        # Final score with preferences
        final_score = base_score * type_multiplier * sector_multiplier

        # Clip to 0-100
        return max(0, min(100, final_score))
    
    def _calculate_novelty(self, catalyst: Catalyst) -> float:
        """
        Calculate how novel/unique this catalyst is
        
        Returns: 0-100 score
        """
        # Check for similar recent catalysts
        if not catalyst.company:
            return 50.0  # Default
        
        recent_catalysts = self.db_session.query(Catalyst).filter(
            Catalyst.company_id == catalyst.company_id,
            Catalyst.catalyst_type == catalyst.catalyst_type,
            Catalyst.detected_at >= datetime.utcnow() - timedelta(days=30)
        ).count()
        
        if recent_catalysts == 0:
            return 100.0  # Completely novel
        elif recent_catalysts == 1:
            return 80.0   # Rare
        elif recent_catalysts <= 3:
            return 50.0   # Somewhat common
        else:
            return 20.0   # Very common
    
    def _calculate_timing(self, catalyst: Catalyst) -> float:
        """
        Calculate timing importance
        
        Returns: 0-100 score
        """
        if catalyst.is_time_sensitive:
            return 100.0
        
        # Check how recent the filing is
        if catalyst.filing:
            hours_old = (datetime.utcnow() - catalyst.filing.filing_date).total_seconds() / 3600
            
            if hours_old < 1:
                return 100.0  # Breaking news
            elif hours_old < 4:
                return 80.0   # Very recent
            elif hours_old < 24:
                return 60.0   # Recent
            else:
                return 40.0   # Older
        
        return 50.0  # Default
    
    def _calculate_sector_momentum(self, catalyst: Catalyst) -> float:
        """
        Calculate sector momentum score
        
        Returns: 0-100 score
        """
        if not catalyst.company or not catalyst.company.sector:
            return 50.0
        
        # Count recent catalysts in same sector
        sector_catalysts = self.db_session.query(Catalyst).join(Company).filter(
            Company.sector == catalyst.company.sector,
            Catalyst.detected_at >= datetime.utcnow() - timedelta(days=7)
        ).count()
        
        # More activity = higher momentum
        if sector_catalysts >= 10:
            return 90.0  # Hot sector
        elif sector_catalysts >= 5:
            return 70.0  # Active sector
        elif sector_catalysts >= 2:
            return 50.0  # Normal
        else:
            return 30.0  # Quiet sector

    def _calculate_quantitative_impact(self, catalyst: Catalyst) -> float:
        """
        Calculate quantitative financial impact score

        Returns: 0-100 score
        """
        if not catalyst.company:
            return 50.0  # Default

        # Get latest financial metrics
        latest_metrics = self.db_session.query(FinancialMetrics).filter(
            FinancialMetrics.company_id == catalyst.company_id
        ).order_by(
            FinancialMetrics.period_end_date.desc()
        ).first()

        if not latest_metrics:
            return 50.0  # No financial data

        score = 50.0  # Start neutral

        # Strong revenue growth = high impact
        if latest_metrics.revenue_growth_yoy:
            if latest_metrics.revenue_growth_yoy > 30:
                score += 30
            elif latest_metrics.revenue_growth_yoy > 20:
                score += 20
            elif latest_metrics.revenue_growth_yoy > 10:
                score += 10
            elif latest_metrics.revenue_growth_yoy < -10:
                score -= 10

        # Margin expansion = high impact
        if latest_metrics.gross_margin:
            # Check if margins are improving (need historical comparison)
            prev_metrics = self.db_session.query(FinancialMetrics).filter(
                FinancialMetrics.company_id == catalyst.company_id,
                FinancialMetrics.period_end_date < latest_metrics.period_end_date
            ).order_by(
                FinancialMetrics.period_end_date.desc()
            ).first()

            if prev_metrics and prev_metrics.gross_margin:
                margin_change = latest_metrics.gross_margin - prev_metrics.gross_margin
                if margin_change > 5:  # 5% margin expansion
                    score += 15
                elif margin_change > 2:
                    score += 10

        # High FCF = financial strength
        if latest_metrics.free_cash_flow and latest_metrics.revenue:
            fcf_margin = (latest_metrics.free_cash_flow / latest_metrics.revenue) * 100
            if fcf_margin > 20:  # 20%+ FCF margin
                score += 10

        return max(0, min(100, score))

    def _calculate_peer_comparison_score(self, catalyst: Catalyst) -> float:
        """
        Calculate score based on peer comparison

        Returns: 0-100 score
        """
        if not catalyst.company:
            return 50.0

        try:
            # Check if company is outperforming peers
            outperformance = self.peer_analyzer.is_outperformer(catalyst.company_id)

            if outperformance.get('is_outperformer'):
                # Company is outperformer - boost score
                confidence = outperformance.get('confidence', 0.5)
                num_signals = len(outperformance.get('signals', []))

                # Higher score for strong outperformance
                if num_signals >= 3:
                    return 90.0  # All signals positive
                elif num_signals >= 2:
                    return 75.0  # Strong outperformer
                else:
                    return 65.0  # Moderate outperformer
            else:
                # Not outperforming - neutral to negative
                return 40.0

        except Exception as e:
            logger.warning(f"Peer comparison failed: {e}")
            return 50.0  # Default if comparison fails

    def should_alert(self, catalyst: Catalyst, score: float) -> bool:
        """
        Decide if we should send alert

        Considers:
        - Sentiment filtering (positive catalysts only)
        - Quality filtering (reject spam)
        - Score vs threshold
        - Deduplication
        - Rate limiting
        """
        # 0. Sentiment check - ONLY alert on positive/bullish catalysts
        if not self._is_positive_catalyst(catalyst):
            logger.info(f"Skipping negative/bearish catalyst: {catalyst.catalyst_type} - {catalyst.title}")
            return False

        # 1. Quality check - reject spam/noise
        if not self._is_high_quality_catalyst(catalyst):
            logger.info(f"Skipping low-quality catalyst: {catalyst.title}")
            return False

        # 2. Score check
        if score < self.alert_threshold:
            return False

        # 2. Deduplication check
        if self._is_duplicate(catalyst):
            logger.info(f"Skipping duplicate catalyst: {catalyst.title}")
            return False

        # 3. Rate limiting (max 10 alerts per hour)
        recent_alerts = self.db_session.query(Alert).filter(
            Alert.sent_at >= datetime.utcnow() - timedelta(hours=1)
        ).count()

        if recent_alerts >= 10:
            logger.warning("Rate limit: Too many alerts in last hour")
            return False

        # 4. Create outcome tracking for learning (best effort, don't fail if it errors)
        if outcome_tracker:
            try:
                outcome_tracker.create_outcome_tracking(catalyst)
            except Exception as e:
                logger.debug(f"Could not create outcome tracking: {e}")

        return True

    def _is_positive_catalyst(self, catalyst: Catalyst) -> bool:
        """
        Filter to ONLY alert on positive/bullish catalysts

        REJECT (Negative/Bearish):
        - Financial distress, losses, deficits
        - Regulatory warnings, FDA rejections
        - Lawsuits, investigations
        - Executive departures
        - Dividend cuts, guidance cuts
        - Asset impairments, writedowns

        ACCEPT (Positive/Bullish):
        - Revenue growth, earnings beats
        - New products, approvals
        - Strategic partnerships, M&A
        - Buybacks, dividends
        - Contract wins
        """
        catalyst_type = catalyst.catalyst_type.upper()
        title_lower = catalyst.title.lower()
        description_lower = (catalyst.description or '').lower()

        # NEGATIVE catalyst types to REJECT
        negative_types = {
            'FINANCIAL_DISTRESS',
            'BANKRUPTCY',
            'INVESTIGATION',
            'LAWSUIT',
            'DELISTING',
            'EXECUTIVE_DEPARTURE',
            'DIVIDEND_CUT',
            'GUIDANCE_LOWERED',
            'REGULATORY_WARNING',
            'FDA_REJECTION',
            'GOING_CONCERN',
            'ASSET_IMPAIRMENT',
            'WRITEDOWN',
            'RESTATEMENT',
            'ACCOUNTING_ISSUE'
        }

        if catalyst_type in negative_types:
            return False

        # Check for negative keywords in title/description
        negative_keywords = [
            'deficit', 'loss', 'losses', 'lost',
            'bankrupt', 'investigation', 'lawsuit', 'sued',
            'warning', 'rejection', 'rejected', 'failed',
            'delisting', 'delist', 'concern', 'impairment',
            'writedown', 'write-down', 'restatement', 'missed',
            'decline', 'declined', 'falling', 'dropped',
            'default', 'breach', 'violation', 'terminated',
            'withdrawal', 'withdrew', 'suspended', 'halt',
            'layoff', 'layoffs', 'restructuring charges',
            'going concern', 'accumulated deficit', 'negative equity',
            'cash crunch', 'liquidity crisis', 'debt covenant'
        ]

        # Count negative keywords (allow some false positives but be strict)
        negative_count = sum(1 for keyword in negative_keywords if keyword in title_lower or keyword in description_lower)

        # If 2+ negative keywords, likely a negative catalyst
        if negative_count >= 2:
            return False

        # POSITIVE catalyst types to ACCEPT
        positive_types = {
            'EARNINGS_BEAT',
            'REVENUE_GROWTH',
            'NEW_PRODUCT',
            'FDA_APPROVAL',
            'REGULATORY_APPROVAL',
            'M&A_ACQUISITION',
            'M&A_MERGER',
            'PARTNERSHIP',
            'CONTRACT_WIN',
            'BUYBACK',
            'DIVIDEND_INCREASE',
            'GUIDANCE_RAISED',
            'EXPANSION',
            'INNOVATION',
            'PATENT_GRANT',
            'MARKET_EXPANSION'
        }

        if catalyst_type in positive_types:
            return True

        # For unknown/neutral types, check for positive keywords
        positive_keywords = [
            'growth', 'increase', 'beat', 'exceeded',
            'approval', 'approved', 'awarded', 'won',
            'partnership', 'acquisition', 'merger', 'buyback',
            'dividend', 'expansion', 'innovation', 'patent',
            'breakthrough', 'launch', 'new product', 'contract',
            'upgrade', 'raised', 'positive', 'strong',
            'record', 'highest', 'outperform'
        ]

        positive_count = sum(1 for keyword in positive_keywords if keyword in title_lower or keyword in description_lower)

        # If more positive than negative keywords, accept
        if positive_count > negative_count:
            return True

        # Default: reject if uncertain
        logger.debug(f"Uncertain catalyst sentiment: {catalyst_type} - {title_lower[:50]}")
        return False

    def _is_high_quality_catalyst(self, catalyst: Catalyst) -> bool:
        """
        Filter out low-quality/spam catalysts

        Reject:
        - Class action lawsuits (spam)
        - Generic announcements without specifics
        - Low-materiality partnerships (fragrances, hotels, etc.)
        - Penny stocks without fundamentals
        - Non-material catalysts (conferences, awards, etc.)
        """
        title_lower = catalyst.title.lower()

        # Filter out class action lawsuit spam
        spam_keywords = [
            'class action',
            'lawsuit reminder',
            'sued for securities law',
            'securities fraud',
            'shareholder rights',
            'rosen law firm',
            'bronstein, gewirtz',
            'pomerantz law firm',
            'deadline reminder',
            'investigation'
        ]

        for keyword in spam_keywords:
            if keyword in title_lower:
                logger.debug(f"Rejected spam catalyst: {keyword} in {catalyst.title}")
                return False

        # Filter out low-materiality consumer product catalysts
        low_materiality_keywords = [
            'fragrance line',
            'home fragrance',
            'candle collection',
            'scent launch',
            'hotel collection',
            'bed linens',
            'home decor',
            'pillow collection',
            'seasonal collection',
            'limited edition',
            'exclusive line',
            'gift set',
            'holiday collection',
            'valentine',
            'christmas collection',
            'museum partnership',  # Unless it's a major museum deal with revenue
            'awards ceremony',
            'conference attendance',
            'trade show',
            'webinar',
            'podcast launch',
            'blog post',
            'press mention'
        ]

        # Allow if it has material $ amount (>$10M) even with these keywords
        has_material_amount = False
        if '$' in catalyst.title or catalyst.description:
            # Extract dollar amounts
            import re
            text = f"{catalyst.title} {catalyst.description or ''}"
            amounts = re.findall(r'\$(\d+(?:\.\d+)?)\s*(million|billion|M|B)', text, re.IGNORECASE)
            for amount, unit in amounts:
                value = float(amount)
                if unit.lower() in ['billion', 'b']:
                    value *= 1000
                if value >= 10:  # $10M+
                    has_material_amount = True
                    break

        if not has_material_amount:
            for keyword in low_materiality_keywords:
                if keyword in title_lower:
                    logger.debug(f"Rejected low-materiality catalyst: {keyword} in {catalyst.title}")
                    return False

        # Require specific dollar amounts or percentages for financial catalysts
        financial_types = ['BUYBACK', 'FINANCING', 'RESTRUCTURING']
        if catalyst.catalyst_type in financial_types:
            # Should have $ or % in title/description
            if '$' not in catalyst.title and '%' not in catalyst.title:
                logger.debug(f"Rejected vague financial catalyst: {catalyst.title}")
                return False

        # Check for partnership catalysts - require material specifics
        if catalyst.catalyst_type == 'PARTNERSHIP':
            # Partnerships should have revenue potential or specific metrics
            partnership_quality_keywords = [
                'acquisition',
                'merger',
                'joint venture',
                'revenue sharing',
                'licensing deal',
                'distribution agreement',
                'supply agreement',
                'strategic alliance',
                'co-development',
                '$'  # Dollar amount mentioned
            ]

            has_quality_indicator = any(kw in title_lower for kw in partnership_quality_keywords)
            if not has_quality_indicator:
                logger.debug(f"Rejected low-quality partnership: {catalyst.title}")
                return False

        # Filter out NEW_PRODUCT catalysts unless they're material
        if catalyst.catalyst_type == 'NEW_PRODUCT':
            # Must have material indicators
            material_product_keywords = [
                'fda approval',
                'fda clearance',
                'regulatory approval',
                'patent granted',
                'clinical trial',
                'market launch',
                '$',  # Revenue projection
                'billion',
                'million'
            ]

            has_material_indicator = any(kw in title_lower for kw in material_product_keywords)
            if not has_material_indicator:
                logger.debug(f"Rejected non-material product launch: {catalyst.title}")
                return False

        # Check market cap if company exists
        if catalyst.company:
            # Get market cap from yfinance or database
            try:
                import yfinance as yf
                if catalyst.company.ticker:
                    ticker = yf.Ticker(catalyst.company.ticker)
                    info = ticker.info
                    market_cap = info.get('marketCap')

                    if market_cap:
                        # Require at least $50M market cap (filter out micro-caps)
                        if market_cap < 50_000_000:
                            logger.debug(f"Rejected micro-cap company: ${market_cap:,.0f} market cap")
                            return False
            except Exception as e:
                logger.debug(f"Could not check market cap: {e}")

        return True
    
    def _is_duplicate(self, catalyst: Catalyst) -> bool:
        """
        Check if similar catalyst was recently alerted
        
        Uses fuzzy matching on:
        - Company
        - Catalyst type
        - Key terms in title
        """
        if not catalyst.company:
            return False
        
        # Create hash of key features
        key = f"{catalyst.company_id}_{catalyst.catalyst_type}_{catalyst.title[:50]}"
        catalyst_hash = hashlib.md5(key.encode()).hexdigest()
        
        # Check recent alerts
        recent = self.db_session.query(Catalyst).filter(
            Catalyst.company_id == catalyst.company_id,
            Catalyst.catalyst_type == catalyst.catalyst_type,
            Catalyst.is_alert_sent == True,
            Catalyst.detected_at >= datetime.utcnow() - timedelta(hours=24)
        ).all()
        
        for r in recent:
            # Check title similarity
            if self._similarity(catalyst.title, r.title) > 0.7:
                return True
        
        return False
    
    def _similarity(self, str1: str, str2: str) -> float:
        """Calculate simple string similarity"""
        words1 = set(str1.lower().split())
        words2 = set(str2.lower().split())
        
        if not words1 or not words2:
            return 0.0
        
        intersection = words1.intersection(words2)
        union = words1.union(words2)
        
        return len(intersection) / len(union)
    
    def record_feedback(self, catalyst_id: int, feedback: str):
        """
        Learn from user feedback
        
        Args:
            catalyst_id: Catalyst ID
            feedback: 'positive', 'negative', 'mute_type'
        """
        catalyst = self.db_session.query(Catalyst).get(catalyst_id)
        if not catalyst:
            return
        
        if feedback == 'positive':
            # Increase preference for this type
            self.type_preferences[catalyst.catalyst_type] *= 1.1
            
            # Increase preference for this sector
            if catalyst.company and catalyst.company.sector:
                self.sector_preferences[catalyst.company.sector] *= 1.1
            
            # Maybe lower threshold (we're missing good stuff) - clamped to min
            self.alert_threshold = max(self.min_threshold, self.alert_threshold - 1)

            logger.info(f"Learned: User likes {catalyst.catalyst_type}")

        elif feedback == 'negative':
            # Decrease preference for this type
            self.type_preferences[catalyst.catalyst_type] *= 0.9

            # Decrease preference for this sector
            if catalyst.company and catalyst.company.sector:
                self.sector_preferences[catalyst.company.sector] *= 0.9

            # Maybe raise threshold (too many false positives) - clamped to max
            self.alert_threshold = min(self.max_threshold, self.alert_threshold + 1)
            
            logger.info(f"Learned: User dislikes {catalyst.catalyst_type}")
        
        elif feedback == 'mute_type':
            # Heavily penalize this type
            self.type_preferences[catalyst.catalyst_type] = 0.1
            
            logger.info(f"Learned: User muted {catalyst.catalyst_type}")
        
        # Save preferences
        self.save_preferences()
        
        # Update catalyst
        catalyst.user_rating = 1 if feedback == 'positive' else -1
        self.db_session.commit()
    
    def optimize(self):
        """
        Weekly optimization based on historical feedback
        """
        # Get all rated catalysts from last 30 days
        rated = self.db_session.query(Catalyst).filter(
            Catalyst.user_rating.isnot(None),
            Catalyst.detected_at >= datetime.utcnow() - timedelta(days=30)
        ).all()
        
        if len(rated) < 5:
            logger.info("Not enough feedback data for optimization")
            return
        
        # Calculate engagement rate
        positive = sum(1 for c in rated if c.user_rating > 0)
        total = len(rated)
        engagement_rate = positive / total
        
        logger.info(f"Engagement rate: {engagement_rate:.2%}")
        
        # Adjust threshold based on engagement
        if engagement_rate < 0.3:
            # Too many false positives
            self.alert_threshold = min(90, self.alert_threshold + 5)
            logger.info(f"Raising threshold to {self.alert_threshold}")
        elif engagement_rate > 0.7:
            # We're too conservative
            self.alert_threshold = max(50, self.alert_threshold - 5)
            logger.info(f"Lowering threshold to {self.alert_threshold}")
        
        self.save_preferences()
    
    def close(self):
        """Close database session"""
        self.db_session.close()


# Global instance
scorer = IntelligentScorer()


if __name__ == "__main__":
    # Test scoring
    from database.models import Catalyst
    
    scorer = IntelligentScorer()
    
    # Create test catalyst
    test_catalyst = Catalyst(
        catalyst_type='M&A_ACQUISITION',
        title='Test Acquisition',
        materiality_score=80,
        confidence_score=0.95,
        is_time_sensitive=True
    )
    
    score = scorer.calculate_score(test_catalyst)
    print(f"Test score: {score:.2f}/100")
    print(f"Alert threshold: {scorer.alert_threshold:.2f}")
    print(f"Should alert: {scorer.should_alert(test_catalyst, score)}")
