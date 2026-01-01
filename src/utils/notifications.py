"""
Telegram-Only Notification System
Autonomous, interactive notifications with learning
"""

import os
import sys
from typing import List, Dict, Optional
from datetime import datetime
import requests
from loguru import logger
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from database.models import db, Catalyst, Alert, Company, FinancialMetrics
from analyzers.peer_analyzer import PeerAnalyzer


class TelegramNotifier:
    """Telegram-only notification system with interactive features"""
    
    def __init__(self, bot_token: Optional[str] = None, chat_id: Optional[str] = None):
        self.bot_token = bot_token or os.getenv("TELEGRAM_BOT_TOKEN")
        self.chat_id = chat_id or os.getenv("TELEGRAM_CHAT_ID")
        
        if not self.bot_token or not self.chat_id:
            logger.warning("Telegram not configured. Set TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID")
            self.enabled = False
        else:
            self.enabled = True
            logger.info("Telegram notifier initialized")
        
        self.base_url = f"https://api.telegram.org/bot{self.bot_token}"
        self.db_session = db.get_session()
        self.peer_analyzer = PeerAnalyzer()
    
    def send_message(self, text: str, parse_mode: str = "HTML", reply_markup: Optional[Dict] = None) -> bool:
        """Send Telegram message"""
        if not self.enabled:
            return False
        
        try:
            payload = {
                "chat_id": self.chat_id,
                "text": text,
                "parse_mode": parse_mode
            }
            
            if reply_markup:
                payload["reply_markup"] = reply_markup
            
            response = requests.post(
                f"{self.base_url}/sendMessage",
                json=payload,
                timeout=10
            )
            response.raise_for_status()
            logger.info("Telegram message sent successfully")
            return True
            
        except Exception as e:
            logger.error(f"Failed to send Telegram message: {e}")
            return False
    
    def notify_catalyst(self, catalyst: Catalyst, score: float) -> bool:
        """
        Send catalyst notification with interactive buttons
        
        Args:
            catalyst: Catalyst object
            score: Final composite score (0-100)
        """
        if not self.enabled:
            return False
        
        ticker = catalyst.company.ticker if catalyst.company else 'N/A'
        company_name = catalyst.company.name if catalyst.company else 'Unknown'
        
        # Determine emoji based on catalyst type
        type_emoji = self._get_type_emoji(catalyst.catalyst_type)

        # Get financial metrics
        financial_context = self._get_financial_context(catalyst.company_id) if catalyst.company_id else ""

        # Get peer comparison
        peer_context = self._get_peer_context(catalyst.company_id) if catalyst.company_id else ""

        # Format message
        message = f"""
🚀 <b>New Catalyst Alert!</b>

{type_emoji} <b>{ticker}</b> - {company_name}
━━━━━━━━━━━━━━━━━━━━━━━

<b>Catalyst:</b> {catalyst.title}

<b>Type:</b> {catalyst.catalyst_type}
<b>Final Score:</b> {score:.0f}/100 ⭐

📊 <b>Metrics:</b>
• Materiality: {catalyst.materiality_score:.0f}/100
• Sentiment: {self._format_sentiment(catalyst.sentiment_score)}
• Confidence: {catalyst.confidence_score:.0%}

💡 <b>Description:</b>
{catalyst.description}
"""

        # Add financial context if available
        if financial_context:
            message += f"\n{financial_context}"

        # Add peer comparison if available
        if peer_context:
            message += f"\n{peer_context}"

        message += f"""

📝 <b>Evidence:</b>
<i>{catalyst.evidence[:200]}...</i>

⏰ Detected: {catalyst.detected_at.strftime('%Y-%m-%d %H:%M')}
"""
        
        # Interactive buttons
        keyboard = {
            "inline_keyboard": [[
                {"text": "👍 Useful", "callback_data": f"feedback_up_{catalyst.id}"},
                {"text": "👎 Skip", "callback_data": f"feedback_down_{catalyst.id}"},
                {"text": "🔇 Mute Type", "callback_data": f"mute_type_{catalyst.id}"}
            ]]
        }
        
        success = self.send_message(message, reply_markup=keyboard)
        
        if success:
            # Record alert
            alert = Alert(
                catalyst_id=catalyst.id,
                channel='telegram',
                status='sent',
                sent_at=datetime.utcnow(),
                delivery_confirmed=True,
                delivered_at=datetime.utcnow()
            )
            self.db_session.add(alert)
            catalyst.is_alert_sent = True
            catalyst.alert_sent_at = datetime.utcnow()
            self.db_session.commit()
        
        return success
    
    def send_daily_summary(self, catalysts: List[Catalyst]) -> bool:
        """Send daily summary of catalysts"""
        if not self.enabled or not catalysts:
            return False
        
        # Group by type
        by_type = {}
        for cat in catalysts:
            if cat.catalyst_type not in by_type:
                by_type[cat.catalyst_type] = []
            by_type[cat.catalyst_type].append(cat)
        
        message = f"""
📊 <b>Daily Catalyst Summary</b>
📅 {datetime.now().strftime('%Y-%m-%d')}

Total Catalysts Detected: {len(catalysts)}
━━━━━━━━━━━━━━━━━━━━━━━

"""
        
        for cat_type, cats in by_type.items():
            message += f"\n<b>{cat_type}</b> ({len(cats)})\n"
            for cat in cats[:3]:  # Top 3 per type
                ticker = cat.company.ticker if cat.company else 'N/A'
                message += f"  • {ticker}: {cat.title[:40]}...\n"
        
        return self.send_message(message)
    
    def send_status(self, stats: Dict) -> bool:
        """Send system status"""
        if not self.enabled:
            return False
        
        message = f"""
⚙️ <b>System Status</b>

<b>Database:</b>
• Companies: {stats.get('companies', 0)}
• Filings: {stats.get('filings', 0)}
• Catalysts: {stats.get('catalysts', 0)}
• Unprocessed: {stats.get('unprocessed', 0)}

<b>Performance:</b>
• Uptime: {stats.get('uptime', 'N/A')}
• Last Collection: {stats.get('last_collection', 'N/A')}
• Alerts Sent: {stats.get('alerts_sent', 0)}

✅ System running normally
"""
        
        return self.send_message(message)
    
    def send_error(self, error_msg: str) -> bool:
        """Send error notification"""
        if not self.enabled:
            return False
        
        message = f"""
⚠️ <b>System Error</b>

{error_msg}

Please check logs for details.
"""
        return self.send_message(message)
    
    def _get_type_emoji(self, catalyst_type: str) -> str:
        """Get emoji for catalyst type"""
        emoji_map = {
            'M&A': '🤝',
            'CAPEX': '🏗️',
            'NEW_PRODUCT': '🚀',
            'NEW_MARKET': '🌍',
            'PARTNERSHIP': '🤝',
            'MARGIN_EXPANSION': '📈',
            'REVENUE_BEAT': '💰',
            'EARNINGS_BEAT': '💵',
            'DIVIDEND': '💸',
            'BUYBACK': '🔄',
            'MANAGEMENT_CHANGE': '👔',
            'RESTRUCTURING': '🔧',
            'REGULATORY_APPROVAL': '✅',
            'CONTRACT_WIN': '📜',
        }
        
        for key, emoji in emoji_map.items():
            if key in catalyst_type:
                return emoji
        return '📊'
    
    def _format_sentiment(self, score: float) -> str:
        """Format sentiment score with emoji"""
        if score > 0.5:
            return f"+{score:.2f} 😊"
        elif score < -0.5:
            return f"{score:.2f} 😟"
        else:
            return f"{score:.2f} 😐"

    def _get_financial_context(self, company_id: int) -> str:
        """Get financial metrics context for alert"""
        try:
            latest_metrics = self.db_session.query(FinancialMetrics).filter(
                FinancialMetrics.company_id == company_id
            ).order_by(
                FinancialMetrics.period_end_date.desc()
            ).first()

            if not latest_metrics:
                return ""

            context = "\n💰 <b>Financials:</b>\n"

            # Revenue
            if latest_metrics.revenue:
                rev_text = f"${latest_metrics.revenue / 1e9:.2f}B" if latest_metrics.revenue >= 1e9 else f"${latest_metrics.revenue / 1e6:.0f}M"
                context += f"• Revenue: {rev_text}"

                if latest_metrics.revenue_growth_yoy:
                    growth_emoji = "📈" if latest_metrics.revenue_growth_yoy > 0 else "📉"
                    context += f" ({latest_metrics.revenue_growth_yoy:+.1f}% YoY {growth_emoji})"
                context += "\n"

            # Margins
            if latest_metrics.gross_margin:
                context += f"• Gross Margin: {latest_metrics.gross_margin:.1f}%"
                if latest_metrics.net_margin:
                    context += f" | Net: {latest_metrics.net_margin:.1f}%"
                context += "\n"

            # EPS
            if latest_metrics.eps_diluted:
                context += f"• EPS: ${latest_metrics.eps_diluted:.2f}"
                if latest_metrics.earnings_growth_yoy:
                    context += f" ({latest_metrics.earnings_growth_yoy:+.1f}% YoY)"
                context += "\n"

            return context

        except Exception as e:
            logger.warning(f"Failed to get financial context: {e}")
            return ""

    def _get_peer_context(self, company_id: int) -> str:
        """Get peer comparison context for alert"""
        try:
            context_text = self.peer_analyzer.generate_peer_context(company_id)

            if context_text:
                return f"\n{context_text}\n"

            return ""

        except Exception as e:
            logger.warning(f"Failed to get peer context: {e}")
            return ""

    def close(self):
        """Close database session"""
        self.db_session.close()
        self.peer_analyzer.close()


# Global instance
notifier = TelegramNotifier()


if __name__ == "__main__":
    # Test notification
    notifier = TelegramNotifier()
    
    if notifier.enabled:
        notifier.send_message("🧪 Test message from Catalyst Detector!")
        print("✅ Test notification sent!")
    else:
        print("❌ Telegram not configured. Set TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID in .env")
