"""
Catalyst Outcome Tracker
Automatically track stock performance after catalyst detection for learning
"""

import os
import sys
from typing import Optional, Dict
from datetime import datetime, timedelta
from loguru import logger

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from database.models import Catalyst, CatalystOutcome, Company, db

try:
    import yfinance as yf
except ImportError:
    logger.warning("yfinance not installed - outcome tracking disabled")
    yf = None


class CatalystOutcomeTracker:
    """Track and learn from catalyst outcomes"""

    def __init__(self):
        self.db_session = db.get_session()

    def create_outcome_tracking(self, catalyst: Catalyst) -> Optional[CatalystOutcome]:
        """
        Create outcome tracking record when catalyst is detected

        Args:
            catalyst: The detected catalyst

        Returns:
            CatalystOutcome record or None if failed
        """
        if not yf or not catalyst.company or not catalyst.company.ticker:
            return None

        try:
            ticker = catalyst.company.ticker
            stock = yf.Ticker(ticker)

            # Get current price and volume
            hist = stock.history(period='1d')
            if hist.empty:
                logger.warning(f"Could not fetch price data for {ticker}")
                return None

            current_price = float(hist['Close'].iloc[-1])
            current_volume = int(hist['Volume'].iloc[-1])

            # Get market cap
            info = stock.info
            market_cap = info.get('marketCap')

            # Create outcome record
            outcome = CatalystOutcome(
                catalyst_id=catalyst.id,
                price_at_detection=current_price,
                volume_at_detection=current_volume,
                market_cap_at_detection=market_cap,
                next_update_due=datetime.utcnow() + timedelta(days=1),  # Update tomorrow
                metadata_json={'ticker': ticker}
            )

            self.db_session.add(outcome)
            self.db_session.commit()

            logger.info(f"Created outcome tracking for catalyst {catalyst.id} ({ticker} @ ${current_price:.2f})")
            return outcome

        except Exception as e:
            logger.error(f"Failed to create outcome tracking: {e}")
            self.db_session.rollback()
            return None

    def update_outcome(self, outcome: CatalystOutcome) -> bool:
        """
        Update outcome with latest price data

        Args:
            outcome: The outcome record to update

        Returns:
            True if updated successfully
        """
        if not yf:
            return False

        try:
            ticker = outcome.metadata_json.get('ticker') if outcome.metadata_json else None
            if not ticker:
                logger.warning(f"No ticker in outcome {outcome.id} metadata")
                return False

            stock = yf.Ticker(ticker)

            # Calculate days since detection
            days_since = (datetime.utcnow() - outcome.created_at).days

            # Get historical data since detection
            hist = stock.history(start=outcome.created_at, end=datetime.utcnow())

            if hist.empty:
                logger.warning(f"No price data available for {ticker}")
                return False

            # Get current price
            current_price = float(hist['Close'].iloc[-1])

            # Calculate max upside and drawdown
            prices = hist['Close'].values
            max_price = float(prices.max())
            min_price = float(prices.min())

            max_upside_pct = ((max_price - outcome.price_at_detection) / outcome.price_at_detection) * 100
            max_drawdown_pct = ((min_price - outcome.price_at_detection) / outcome.price_at_detection) * 100

            # Find dates of max/min
            max_upside_date = hist[hist['Close'] == max_price].index[0].to_pydatetime()
            max_drawdown_date = hist[hist['Close'] == min_price].index[0].to_pydatetime()

            # Update outcome based on days elapsed
            outcome.max_upside_pct = max_upside_pct
            outcome.max_drawdown_pct = max_drawdown_pct
            outcome.max_upside_date = max_upside_date
            outcome.max_drawdown_date = max_drawdown_date

            # Update specific time periods
            if days_since >= 1 and not outcome.price_1d:
                day_1_data = hist.iloc[min(1, len(hist)-1)]
                outcome.price_1d = float(day_1_data['Close'])
                outcome.return_1d = ((outcome.price_1d - outcome.price_at_detection) / outcome.price_at_detection) * 100

            if days_since >= 3 and not outcome.price_3d:
                day_3_data = hist.iloc[min(3, len(hist)-1)]
                outcome.price_3d = float(day_3_data['Close'])
                outcome.return_3d = ((outcome.price_3d - outcome.price_at_detection) / outcome.price_at_detection) * 100

            if days_since >= 7 and not outcome.price_7d:
                day_7_data = hist.iloc[min(7, len(hist)-1)]
                outcome.price_7d = float(day_7_data['Close'])
                outcome.return_7d = ((outcome.price_7d - outcome.price_at_detection) / outcome.price_at_detection) * 100

                # Calculate average volume
                outcome.avg_volume_7d = int(hist['Volume'].tail(7).mean())
                if outcome.volume_at_detection:
                    outcome.volume_increase_pct = ((outcome.avg_volume_7d - outcome.volume_at_detection) / outcome.volume_at_detection) * 100

            if days_since >= 14 and not outcome.price_14d:
                day_14_data = hist.iloc[min(14, len(hist)-1)]
                outcome.price_14d = float(day_14_data['Close'])
                outcome.return_14d = ((outcome.price_14d - outcome.price_at_detection) / outcome.price_at_detection) * 100

            if days_since >= 30 and not outcome.price_30d:
                day_30_data = hist.iloc[min(30, len(hist)-1)]
                outcome.price_30d = float(day_30_data['Close'])
                outcome.return_30d = ((outcome.price_30d - outcome.price_at_detection) / outcome.price_at_detection) * 100

            if days_since >= 90:
                # Mark as tracking complete after 90 days
                day_90_data = hist.iloc[-1]  # Last available day
                outcome.price_90d = float(day_90_data['Close'])
                outcome.return_90d = ((outcome.price_90d - outcome.price_at_detection) / outcome.price_at_detection) * 100
                outcome.tracking_complete = True

                # Classify outcome
                outcome.outcome_label = self._classify_outcome(outcome)
                outcome.outcome_confidence = self._calculate_confidence(outcome)

            # Set next update time
            if not outcome.tracking_complete:
                if days_since < 7:
                    # Update daily for first week
                    outcome.next_update_due = datetime.utcnow() + timedelta(days=1)
                elif days_since < 30:
                    # Update weekly for first month
                    outcome.next_update_due = datetime.utcnow() + timedelta(days=7)
                else:
                    # Update monthly after that
                    outcome.next_update_due = datetime.utcnow() + timedelta(days=30)
            else:
                outcome.next_update_due = None

            outcome.last_updated = datetime.utcnow()
            self.db_session.commit()

            logger.info(f"Updated outcome {outcome.id}: {ticker} {days_since}d return: {outcome.return_7d or 0:.1f}%")
            return True

        except Exception as e:
            logger.error(f"Failed to update outcome {outcome.id}: {e}")
            outcome.tracking_errors = str(e)
            self.db_session.rollback()
            return False

    def _classify_outcome(self, outcome: CatalystOutcome) -> str:
        """
        Classify the outcome based on performance

        Returns:
            'success', 'failure', 'neutral', or 'volatile'
        """
        # Use 30-day return as primary metric
        return_30d = outcome.return_30d or 0
        max_upside = outcome.max_upside_pct or 0
        max_drawdown = outcome.max_drawdown_pct or 0

        # Check volatility
        volatility = abs(max_upside - max_drawdown)
        if volatility > 50:  # More than 50% range
            return 'volatile'

        # Classify based on 30-day return
        if return_30d > 15:
            return 'success'
        elif return_30d < -15:
            return 'failure'
        else:
            return 'neutral'

    def _calculate_confidence(self, outcome: CatalystOutcome) -> float:
        """Calculate confidence in the outcome classification"""
        # Higher confidence if returns are consistent
        returns = [
            outcome.return_1d or 0,
            outcome.return_3d or 0,
            outcome.return_7d or 0,
            outcome.return_14d or 0,
            outcome.return_30d or 0
        ]

        # Check if all returns have same sign
        positive_count = sum(1 for r in returns if r > 0)
        negative_count = sum(1 for r in returns if r < 0)

        # Confidence is higher if direction is consistent
        if positive_count >= 4 or negative_count >= 4:
            return 0.9
        elif positive_count >= 3 or negative_count >= 3:
            return 0.7
        else:
            return 0.5

    def update_pending_outcomes(self) -> int:
        """
        Update all outcomes that are due for an update

        Returns:
            Number of outcomes updated
        """
        try:
            # Find outcomes due for update
            pending = self.db_session.query(CatalystOutcome).filter(
                CatalystOutcome.tracking_complete == False,
                CatalystOutcome.next_update_due <= datetime.utcnow()
            ).limit(100).all()  # Limit to 100 per run

            updated_count = 0
            for outcome in pending:
                if self.update_outcome(outcome):
                    updated_count += 1

            logger.info(f"Updated {updated_count}/{len(pending)} pending outcomes")
            return updated_count

        except Exception as e:
            logger.error(f"Failed to update pending outcomes: {e}")
            return 0

    def get_similar_outcomes(self, catalyst: Catalyst, limit: int = 10) -> list:
        """
        Find similar catalyst outcomes to learn from

        Args:
            catalyst: The catalyst to find similar outcomes for
            limit: Maximum number of similar outcomes to return

        Returns:
            List of similar CatalystOutcome records
        """
        try:
            # Find outcomes with same catalyst type and similar characteristics
            similar = self.db_session.query(CatalystOutcome).join(
                Catalyst
            ).filter(
                Catalyst.catalyst_type == catalyst.catalyst_type,
                CatalystOutcome.tracking_complete == True,
                CatalystOutcome.id != catalyst.id
            ).limit(limit).all()

            return similar

        except Exception as e:
            logger.error(f"Failed to find similar outcomes: {e}")
            return []

    def close(self):
        """Close database session"""
        self.db_session.close()


# Global instance
outcome_tracker = CatalystOutcomeTracker()
