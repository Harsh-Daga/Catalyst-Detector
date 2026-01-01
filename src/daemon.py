# -*- coding: utf-8 -*-
"""
Autonomous Monitoring Daemon
Runs continuously, collects data, analyzes, and alerts
"""

import os
import sys
import time
import signal
import threading
from datetime import datetime, timedelta
from concurrent.futures import ThreadPoolExecutor, as_completed
from loguru import logger
import psutil
import requests

sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from sqlalchemy.orm import joinedload
from database.models import db, Filing, Catalyst, Company, FinancialMetrics, PressRelease, EarningsCall
from collectors.sec_collector import SECCollector
from collectors.india_collector import IndiaMarketCollector
from collectors.rss_collector import RSSFeedCollector
from collectors.earnings_collector import EarningsCallCollector
from collectors.form4_collector import Form4Collector
from collectors.form13f_collector import Form13FCollector
from analyzers.catalyst_detector import AdvancedCatalystDetector, LLMProvider
from analyzers.sentiment_analyzer import SentimentAnalyzer
from analyzers.financial_analyzer import FinancialAnalyzer
from utils.notifications import TelegramNotifier
from utils.enhanced_notifications import EnhancedNotificationGenerator
from utils.intelligence import IntelligentScorer
from utils.monitoring import get_health_monitor


class CatalystDaemon:
    """Autonomous catalyst detection daemon"""
    
    def __init__(self):
        self.running = False
        self.start_time = datetime.now()

        # Initialize components
        self.db_session = db.get_session()
        self.notifier = TelegramNotifier()
        self.enhanced_notifier = EnhancedNotificationGenerator()
        self.scorer = IntelligentScorer()
        self.health_monitor = get_health_monitor()

        # Analyzers
        self.sentiment_analyzer = SentimentAnalyzer()
        self.catalyst_detector = AdvancedCatalystDetector(
            primary_provider=LLMProvider.GROQ,
            fallback_provider=LLMProvider.OLLAMA,
            use_rag=False  # Disable vector DB for local mode
        )
        self.financial_analyzer = FinancialAnalyzer()

        # Collectors
        self.sec_collector = None
        self.india_collector = None
        self.rss_collector = None
        self.earnings_collector = None
        self.form4_collector = None
        self.form13f_collector = None

        # Telegram bot polling
        self.bot_thread = None
        self.last_update_id = None

        # Stats
        self.stats = {
            'collections': 0,
            'filings_collected': 0,
            'catalysts_detected': 0,
            'alerts_sent': 0,
            'feedback_received': 0,
            'errors': 0,
            'last_collection': None,
            'last_analysis': None
        }

        # Configuration
        self.collection_interval = 15 * 60  # 15 minutes during market hours
        self.analysis_batch_size = int(os.getenv("ANALYSIS_BATCH_SIZE", "10"))  # Analyze 10 at a time
        self.max_workers = int(os.getenv("MAX_WORKERS", "4"))  # Parallel workers
        self.max_memory_mb = 800            # Max memory usage

        logger.info("Catalyst Daemon initialized")
    
    def start(self):
        """Start the daemon"""
        self.running = True

        # Write PID file
        self._write_pid_file()

        # Setup signal handlers for graceful shutdown
        signal.signal(signal.SIGINT, self._signal_handler)
        signal.signal(signal.SIGTERM, self._signal_handler)

        # Start Telegram bot polling in background thread
        if self.notifier.enabled:
            self._start_bot_polling()

        # Send startup notification
        if self.notifier.enabled:
            self.notifier.send_message(
                "🚀 <b>Catalyst Detector Started</b>\n\n"
                "Autonomous monitoring active.\n"
                "Will alert on high-quality catalysts only.\n\n"
                "Use the 👍/👎 buttons to help me learn your preferences!"
            )

        logger.info("Starting autonomous monitoring...")

        # Main loop
        try:
            self._run_main_loop()
        except Exception as e:
            logger.error(f"Fatal error in main loop: {e}")
            if self.notifier.enabled:
                self.notifier.send_error(f"Daemon crashed: {str(e)}")
            raise
        finally:
            self.stop()
    
    def _run_main_loop(self):
        """Main monitoring loop"""
        cycle_count = 0
        
        while self.running:
            cycle_start = time.time()
            cycle_count += 1
            
            try:
                logger.info(f"=== Cycle {cycle_count} started ===")
                
                # 1. Collection phase (every cycle)
                self._collection_phase(cycle_count)
                
                # 2. Analysis phase (continuous)
                self._analysis_phase()
                
                # 3. Memory check
                self._check_memory()
                
                # 4. Weekly optimization
                if cycle_count % 100 == 0:  # Every ~100 cycles = weekly
                    self._weekly_optimization()
                
                # 5. Calculate next interval
                elapsed = time.time() - cycle_start
                interval = self._get_adaptive_interval()
                sleep_time = max(60, interval - elapsed)  # At least 1 min
                
                logger.info(f"Cycle {cycle_count} complete in {elapsed:.1f}s. Sleeping {sleep_time:.0f}s")
                time.sleep(sleep_time)
                
            except Exception as e:
                logger.error(f"Error in cycle {cycle_count}: {e}")
                self.stats['errors'] += 1
                self.health_monitor.record_error('daemon', 'cycle_error')
                time.sleep(60)  # Wait 1 min before retry
                continue
    
    def _collection_phase(self, cycle_count: int = 0):
        """Collect new data from all sources"""
        logger.info("Starting collection phase...")
        
        collected = 0
        
        try:
            # SEC filings - collect 8-K, 10-K, and 10-Q
            logger.info("Collecting SEC filings...")
            if not self.sec_collector:
                self.sec_collector = SECCollector()

            # Collect 8-K (material events) - daily
            sec_8k = self.sec_collector.collect_filings(
                filing_types=['8-K'],
                days=1,
                limit=50
            )
            collected += sec_8k
            logger.info(f"Collected {sec_8k} 8-K filings")

            # Collect 10-Q (quarterly) - check last 7 days
            sec_10q = self.sec_collector.collect_filings(
                filing_types=['10-Q'],
                days=7,
                limit=20
            )
            collected += sec_10q
            logger.info(f"Collected {sec_10q} 10-Q filings")

            # Collect 10-K (annual) - check last 30 days
            sec_10k = self.sec_collector.collect_filings(
                filing_types=['10-K'],
                days=30,
                limit=10
            )
            collected += sec_10k
            logger.info(f"Collected {sec_10k} 10-K filings")

            # Don't close - reuse for next cycle

        except Exception as e:
            logger.error(f"SEC collection error: {e}")
            self.health_monitor.record_error('sec_collector', 'collection_error')
        
        try:
            # India markets (if interested) - with timeout protection
            logger.info("Collecting India market announcements...")
            if not self.india_collector:
                self.india_collector = IndiaMarketCollector()

            # Use a timeout to prevent hanging
            import signal
            def timeout_handler(signum, frame):
                raise TimeoutError("India collection took too long")

            # Set 30-second alarm (total time for India collection)
            old_handler = signal.signal(signal.SIGALRM, timeout_handler)
            signal.alarm(30)

            try:
                bse_count = self.india_collector.collect_bse_announcements(days=1)
                collected += bse_count
                logger.info(f"Collected {bse_count} India announcements")
            except TimeoutError:
                logger.warning("India collection timed out after 30 seconds, skipping...")
            finally:
                signal.alarm(0)  # Cancel alarm
                signal.signal(signal.SIGALRM, old_handler)  # Restore handler

            # Don't close - reuse for next cycle

        except Exception as e:
            logger.error(f"India collection error: {e}")
            self.health_monitor.record_error('india_collector', 'collection_error')
        
        try:
            # RSS feeds
            logger.info("Collecting RSS feeds...")
            if not self.rss_collector:
                self.rss_collector = RSSFeedCollector()
            rss_stats = self.rss_collector.run_complete_collection(days_lookback=1)
            collected += rss_stats.get('total', 0)
            logger.info(f"Collected {rss_stats.get('total', 0)} press releases")
            # Don't close - reuse for next cycle
            
        except Exception as e:
            logger.error(f"RSS collection error: {e}")
            self.health_monitor.record_error('rss_collector', 'collection_error')
        
        # Earnings calls collection (weekly - runs less frequently)
        try:
            # Only collect earnings calls once per week (every 7 cycles)
            if cycle_count % 7 == 0:
                logger.info("Collecting earnings calls from Hugging Face datasets...")
                if not self.earnings_collector:
                    try:
                        self.earnings_collector = EarningsCallCollector()
                    except ImportError as e:
                        logger.warning(f"Earnings collector not available: {e}. Install datasets library: pip install datasets")
                        self.earnings_collector = None

                if self.earnings_collector:
                    earnings_count = self.earnings_collector.collect_recent_earnings(days=30, limit=50)
                    collected += earnings_count
                    logger.info(f"Collected {earnings_count} earnings calls")
                    # Don't close - reuse for next cycle
        except Exception as e:
            logger.error(f"Earnings collection error: {e}")
            self.health_monitor.record_error('earnings_collector', 'collection_error')

        # Form 4 (insider trading) collection (daily)
        try:
            logger.info("Collecting Form 4 insider trading filings...")
            if not self.form4_collector:
                self.form4_collector = Form4Collector()

            form4_count = self.form4_collector.collect_form4_filings(days=1, limit=20)
            collected += form4_count
            logger.info(f"Collected {form4_count} Form 4 filings")
        except Exception as e:
            logger.error(f"Form 4 collection error: {e}")
            self.health_monitor.record_error('form4_collector', 'collection_error')

        # Form 13F (institutional holdings) collection (every 3 cycles = ~45 days quarterly)
        try:
            if cycle_count % 30 == 0:  # Less frequent as 13F filed quarterly
                logger.info("Collecting Form 13F institutional holdings...")
                if not self.form13f_collector:
                    self.form13f_collector = Form13FCollector()

                form13f_count = self.form13f_collector.collect_form13f_filings(days=90, limit=50)
                collected += form13f_count
                logger.info(f"Collected {form13f_count} Form 13F filings")
        except Exception as e:
            logger.error(f"Form 13F collection error: {e}")
            self.health_monitor.record_error('form13f_collector', 'collection_error')
        
        # Update stats
        self.stats['collections'] += 1
        self.stats['filings_collected'] += collected
        self.stats['last_collection'] = datetime.now()
        
        logger.info(f"Collection phase complete: {collected} new documents")
    
    def _analysis_phase(self):
        """Analyze unprocessed documents (filings, press releases, earnings calls) with parallel processing"""
        logger.info("Starting analysis phase...")
        
        total_processed = 0
        
        # 1. Process unprocessed filings in parallel
        unprocessed_filings = self.db_session.query(Filing).filter(
            Filing.processed == False
        ).limit(self.analysis_batch_size).all()
        
        if unprocessed_filings:
            logger.info(f"Analyzing {len(unprocessed_filings)} filings in parallel...")
            
            # Process filings in parallel batches
            with ThreadPoolExecutor(max_workers=min(self.max_workers, len(unprocessed_filings))) as executor:
                futures = {executor.submit(self._analyze_filing, filing): filing for filing in unprocessed_filings}
                
                for future in as_completed(futures):
                    filing = futures[future]
                    try:
                        success, catalysts_count = future.result()
                        if success:
                            total_processed += 1
                            self.stats['catalysts_detected'] += catalysts_count
                    except Exception as e:
                        logger.error(f"Error analyzing filing {filing.id}: {e}")
                        self.health_monitor.record_error('filing_analysis', 'analysis_error')
        
        # 2. Process unprocessed press releases in parallel
        unprocessed_releases = self.db_session.query(PressRelease).options(
            joinedload(PressRelease.company)
        ).filter(
            PressRelease.processed == False
        ).limit(self.analysis_batch_size).all()
        
        if unprocessed_releases:
            logger.info(f"Analyzing {len(unprocessed_releases)} press releases in parallel...")
            
            with ThreadPoolExecutor(max_workers=min(self.max_workers, len(unprocessed_releases))) as executor:
                futures = {executor.submit(self._analyze_press_release, release): release for release in unprocessed_releases}
                
                for future in as_completed(futures):
                    release = futures[future]
                    try:
                        success, catalysts_count = future.result()
                        if success:
                            total_processed += 1
                            self.stats['catalysts_detected'] += catalysts_count
                    except Exception as e:
                        logger.error(f"Error analyzing press release {release.id}: {e}")
                        self.health_monitor.record_error('press_release_analysis', 'analysis_error')
        
        # 3. Process unprocessed earnings calls in parallel
        unprocessed_calls = self.db_session.query(EarningsCall).options(
            joinedload(EarningsCall.company)
        ).filter(
            EarningsCall.processed == False
        ).limit(self.analysis_batch_size).all()
        
        if unprocessed_calls:
            logger.info(f"Analyzing {len(unprocessed_calls)} earnings calls in parallel...")
            
            with ThreadPoolExecutor(max_workers=min(self.max_workers, len(unprocessed_calls))) as executor:
                futures = {executor.submit(self._analyze_earnings_call, call): call for call in unprocessed_calls}
                
                for future in as_completed(futures):
                    call = futures[future]
                    try:
                        success, catalysts_count = future.result()
                        if success:
                            total_processed += 1
                            self.stats['catalysts_detected'] += catalysts_count
                    except Exception as e:
                        logger.error(f"Error analyzing earnings call {call.id}: {e}")
                        self.health_monitor.record_error('earnings_call_analysis', 'analysis_error')
        
        if total_processed == 0:
            logger.info("No unprocessed documents to analyze")
        
        self.stats['last_analysis'] = datetime.now()
        logger.info(f"Analysis phase complete: {total_processed} documents processed")
    
    def _analyze_filing(self, filing: Filing) -> tuple[bool, int]:
        """
        Analyze a single filing (used by parallel processing)
        
        Returns:
            Tuple of (success: bool, catalysts_count: int)
        """
        try:
            # Create a new session for this thread
            session = db.get_session()
            
            # Refresh filing from database
            filing = session.query(Filing).filter_by(id=filing.id).first()
            if not filing or filing.processed:
                session.close()
                return False, 0

            # 1. Extract financial metrics from 10-K/10-Q filings
            if filing.filing_type in ['10-K', '10-Q']:
                logger.info(f"Extracting financial metrics from {filing.filing_type} for {filing.company.ticker if filing.company else 'Unknown'}")
                try:
                    metrics = self.financial_analyzer.extract_metrics_from_filing(filing)
                    if metrics:
                        logger.info(f"✅ Extracted financials: Revenue=${metrics.revenue:,.0f}" if metrics.revenue else "✅ Financial extraction complete")
                except Exception as e:
                    logger.warning(f"Failed to extract financial metrics: {e}")

            # 2. Sentiment analysis
            self.sentiment_analyzer.analyze_filing(filing)

            # 3. Catalyst detection
            catalysts = self.catalyst_detector.detect_catalysts(filing=filing)

            # 4. Score and process each catalyst
            catalysts_count = 0
            for catalyst in catalysts:
                score = self.scorer.calculate_score(catalyst)
                
                logger.info(f"Catalyst detected: {catalyst.title} (score: {score:.1f})")
                
                # Should we alert?
                if self.scorer.should_alert(catalyst, score):
                    # Generate rich alert with full details
                    alert_data = self.enhanced_notifier.generate_rich_alert(catalyst, score)
                    success = self.notifier.send_message(
                        alert_data['body'],
                        parse_mode='Markdown'
                    )

                    if success:
                        self.stats['alerts_sent'] += 1
                        logger.info(f"Alert sent for: {catalyst.title}")
                    else:
                        logger.warning("Failed to send alert")
                else:
                    logger.info(f"Skipped alert (score {score:.1f} < threshold {self.scorer.alert_threshold:.1f})")
                
                catalysts_count += 1
            
            # Mark as processed and analyzed
            filing.processed = True
            filing.analyzed = True
            session.commit()
            session.close()
            
            return True, catalysts_count
            
        except Exception as e:
            logger.error(f"Error analyzing filing {filing.id}: {e}")
            self.health_monitor.record_error('filing_analysis', 'processing_error')
            return False, 0
    
    def _analyze_press_release(self, release: PressRelease) -> tuple[bool, int]:
        """
        Analyze a single press release (used by parallel processing)
        
        Returns:
            Tuple of (success: bool, catalysts_count: int)
        """
        try:
            # Create a new session for this thread
            session = db.get_session()
            
            # Refresh release from database
            release = session.query(PressRelease).filter_by(id=release.id).first()
            if not release or release.processed:
                session.close()
                return False, 0
            
            # 1. Sentiment analysis
            text_for_analysis = release.content or release.title
            if text_for_analysis and len(text_for_analysis) > 20:
                sentiment_result = self.sentiment_analyzer.analyze_text(text_for_analysis[:512])
                release.sentiment_score = sentiment_result.get('sentiment_score')
                release.sentiment_label = sentiment_result.get('sentiment_label')

            # 2. Catalyst detection - ALWAYS run if we have any text
            catalysts = []
            if release.company and release.content and len(release.content) > 200:
                # Best case: company matched + full content
                catalysts = self.catalyst_detector.detect_catalysts(press_release=release)
            elif release.content and len(release.content) > 200:
                # No company but have content - analyze anyway
                logger.info(f"Analyzing press release without company: {release.title[:50]}")
                catalysts = self.catalyst_detector.detect_catalysts(text=release.content)
            elif len(release.title) > 30:
                # Last resort: analyze just the title if substantial
                logger.info(f"Analyzing title only: {release.title[:50]}")
                catalysts = self.catalyst_detector.detect_catalysts(text=release.title + "\n\n" + (release.content or ""))
            
            # 3. Score and process each catalyst
            catalysts_count = 0
            for catalyst in catalysts:
                score = self.scorer.calculate_score(catalyst)
                
                logger.info(f"Catalyst detected from press release: {catalyst.title} (score: {score:.1f})")
                
                # Should we alert?
                if self.scorer.should_alert(catalyst, score):
                    # Generate rich alert with full details
                    alert_data = self.enhanced_notifier.generate_rich_alert(catalyst, score)
                    success = self.notifier.send_message(
                        alert_data['body'],
                        parse_mode='Markdown'
                    )

                    if success:
                        self.stats['alerts_sent'] += 1
                        logger.info(f"Alert sent for: {catalyst.title}")
                    else:
                        logger.warning("Failed to send alert")
                else:
                    logger.info(f"Skipped alert (score {score:.1f} < threshold {self.scorer.alert_threshold:.1f})")
                
                catalysts_count += 1
            
            # Mark as processed
            release.processed = True
            session.commit()
            session.close()
            
            return True, catalysts_count
                
        except Exception as e:
            logger.error(f"Error analyzing press release {release.id}: {e}")
            self.health_monitor.record_error('press_release_analysis', 'processing_error')
            return False, 0
    
    def _analyze_earnings_call(self, call: EarningsCall) -> tuple[bool, int]:
        """
        Analyze a single earnings call (used by parallel processing)
        
        Returns:
            Tuple of (success: bool, catalysts_count: int)
        """
        try:
            # Create a new session for this thread
            session = db.get_session()
            
            # Refresh call from database
            call = session.query(EarningsCall).filter_by(id=call.id).first()
            if not call or call.processed:
                session.close()
                return False, 0
            
            # 1. Sentiment analysis
            transcript_content = call.transcript_text or (call.prepared_remarks or "") + "\n\n" + (call.qa_session or "")
            if transcript_content:
                sentiment_result = self.sentiment_analyzer.analyze_text(transcript_content[:512])
                call.sentiment_score = sentiment_result.get('sentiment_score')
                call.sentiment_label = sentiment_result.get('sentiment_label')

            # 2. Guidance extraction (simple pattern matching for now)
            if transcript_content:
                import re
                guidance_patterns = [
                    r'guidance.*?(\$[\d.]+\s*(?:billion|million|B|M))',
                    r'(?:expect|anticipate|forecast).*?revenue.*?(\$[\d.]+\s*(?:billion|million|B|M))',
                    r'(?:raising|increasing|lowering|reducing)\s+(?:our\s+)?guidance'
                ]
                for pattern in guidance_patterns:
                    if re.search(pattern, transcript_content, re.IGNORECASE):
                        call.guidance_provided = True
                        break

            # 3. Catalyst detection
            catalysts = self.catalyst_detector.detect_catalysts(earnings_call=call)

            # 3. Score and process each catalyst
            catalysts_count = 0
            for catalyst in catalysts:
                score = self.scorer.calculate_score(catalyst)
                
                logger.info(f"Catalyst detected from earnings call: {catalyst.title} (score: {score:.1f})")
                
                # Should we alert?
                if self.scorer.should_alert(catalyst, score):
                    # Generate rich alert with full details
                    alert_data = self.enhanced_notifier.generate_rich_alert(catalyst, score)
                    success = self.notifier.send_message(
                        alert_data['body'],
                        parse_mode='Markdown'
                    )

                    if success:
                        self.stats['alerts_sent'] += 1
                        logger.info(f"Alert sent for: {catalyst.title}")
                    else:
                        logger.warning("Failed to send alert")
                else:
                    logger.info(f"Skipped alert (score {score:.1f} < threshold {self.scorer.alert_threshold:.1f})")
                
                catalysts_count += 1
            
            # Mark as processed
            call.processed = True
            session.commit()
            session.close()
            
            return True, catalysts_count
            
        except Exception as e:
            logger.error(f"Error analyzing earnings call {call.id}: {e}")
            return False, 0
    
    def _get_adaptive_interval(self) -> int:
        """
        Get adaptive collection interval based on time of day
        
        Returns: seconds to wait
        """
        now = datetime.now()
        hour = now.hour
        weekday = now.weekday()
        
        # Weekend: slower
        if weekday >= 5:
            return 60 * 60  # 1 hour
        
        # Market hours (9:30 AM - 4:00 PM EST = 6:30 AM - 1:00 PM PST)
        if 6 <= hour < 13:
            return 15 * 60  # 15 minutes - active monitoring
        
        # Pre-market (4:00 AM - 9:30 AM EST = 1:00 AM - 6:30 AM PST)
        elif 1 <= hour < 6:
            return 30 * 60  # 30 minutes
        
        # After-hours
        else:
            return 60 * 60  # 1 hour
    
    def _check_memory(self):
        """Check memory usage and cleanup if needed"""
        process = psutil.Process()
        memory_mb = process.memory_info().rss / 1024 / 1024
        
        logger.info(f"Memory usage: {memory_mb:.1f} MB")
        
        if memory_mb > self.max_memory_mb:
            logger.warning(f"High memory usage: {memory_mb:.1f} MB, cleaning up...")
            
            # Close and recreate DB session
            self.db_session.close()
            self.db_session = db.get_session()
            
            # Force garbage collection
            import gc
            gc.collect()
            
            logger.info("Cleanup complete")
    
    def _weekly_optimization(self):
        """Weekly optimization and learning"""
        logger.info("Running weekly optimization...")
        
        try:
            # Optimize thresholds based on feedback
            self.scorer.optimize()
            
            # Send summary
            total_catalysts = self.db_session.query(Catalyst).filter(
                Catalyst.detected_at >= datetime.now() - timedelta(days=7)
            ).all()
            
            if self.notifier.enabled and total_catalysts:
                self.notifier.send_daily_summary(total_catalysts)
            
            logger.info("Weekly optimization complete")
            
        except Exception as e:
            logger.error(f"Optimization error: {e}")
    
    def _signal_handler(self, sig, frame):
        """Handle shutdown signals gracefully"""
        logger.info(f"Received signal {sig}, shutting down...")
        self.running = False
    
    def stop(self):
        """Stop the daemon gracefully"""
        logger.info("Stopping daemon...")
        
        # Close collectors properly
        if self.sec_collector:
            try:
                self.sec_collector.close()
            except Exception as e:
                logger.warning(f"Error closing SEC collector: {e}")
        if self.india_collector:
            try:
                self.india_collector.close()
            except Exception as e:
                logger.warning(f"Error closing India collector: {e}")
        if self.rss_collector:
            try:
                self.rss_collector.close()
            except Exception as e:
                logger.warning(f"Error closing RSS collector: {e}")
        if self.earnings_collector:
            try:
                self.earnings_collector.close()
            except Exception as e:
                logger.warning(f"Error closing earnings collector: {e}")

        # Send shutdown notification
        if self.notifier.enabled:
            uptime = datetime.now() - self.start_time

            self.notifier.send_message(
                f"⏹️ <b>Catalyst Detector Stopped</b>\n\n"
                f"<b>Session Stats:</b>\n"
                f"• Uptime: {uptime}\n"
                f"• Collections: {self.stats['collections']}\n"
                f"• Filings: {self.stats['filings_collected']}\n"
                f"• Catalysts: {self.stats['catalysts_detected']}\n"
                f"• Alerts: {self.stats['alerts_sent']}\n"
                f"• Feedback: {self.stats['feedback_received']}\n"
                f"• Errors: {self.stats['errors']}"
            )

        # Cleanup
        self.db_session.close()
        self.scorer.close()
        self.notifier.close()

        # Remove PID file
        self._remove_pid_file()

        logger.info("Daemon stopped")

    def _write_pid_file(self):
        """Write PID file"""
        pid_file = "data/daemon.pid"
        os.makedirs(os.path.dirname(pid_file), exist_ok=True)

        with open(pid_file, 'w') as f:
            f.write(str(os.getpid()))

        logger.info(f"PID file written: {pid_file} (PID: {os.getpid()})")

    def _remove_pid_file(self):
        """Remove PID file"""
        pid_file = "data/daemon.pid"

        if os.path.exists(pid_file):
            os.remove(pid_file)
            logger.info("PID file removed")

    def _start_bot_polling(self):
        """Start Telegram bot polling in background thread"""
        logger.info("Starting Telegram bot polling...")

        self.bot_thread = threading.Thread(
            target=self._bot_polling_loop,
            daemon=True,
            name="TelegramBotPoller"
        )
        self.bot_thread.start()

        logger.info("Telegram bot polling started")

    def _bot_polling_loop(self):
        """Background thread: poll for Telegram updates"""
        logger.info("Bot polling loop started")

        while self.running:
            try:
                # Get updates from Telegram
                params = {'timeout': 30}
                if self.last_update_id:
                    params['offset'] = self.last_update_id + 1

                response = requests.get(
                    f"{self.notifier.base_url}/getUpdates",
                    params=params,
                    timeout=35
                )

                if response.status_code == 200:
                    data = response.json()

                    if data.get('ok') and data.get('result'):
                        updates = data['result']

                        for update in updates:
                            self.last_update_id = update['update_id']

                            # Handle callback queries (button clicks)
                            if 'callback_query' in update:
                                self._handle_callback(update['callback_query'])

                else:
                    logger.warning(f"Bot polling error: {response.status_code}")
                    time.sleep(5)

            except Exception as e:
                logger.error(f"Error in bot polling: {e}")
                time.sleep(5)

        logger.info("Bot polling loop stopped")

    def _handle_callback(self, callback_query: dict):
        """
        Handle button click callback from Telegram

        Callback data format:
        - feedback_up_{catalyst_id}
        - feedback_down_{catalyst_id}
        - mute_type_{catalyst_type}
        """
        try:
            callback_data = callback_query.get('data', '')
            callback_id = callback_query['id']

            logger.info(f"Received callback: {callback_data}")

            # Parse callback data
            parts = callback_data.split('_', 2)

            if len(parts) >= 3:
                action = parts[0] + '_' + parts[1]  # feedback_up, feedback_down, mute_type
                value = parts[2]  # catalyst_id or catalyst_type

                # Process feedback
                if action == 'feedback_up':
                    catalyst_id = int(value)
                    self.scorer.record_feedback(catalyst_id, 'positive')

                    # Acknowledge
                    self._answer_callback(callback_id, "👍 Thanks! I'll show more like this")
                    self.stats['feedback_received'] += 1

                elif action == 'feedback_down':
                    catalyst_id = int(value)
                    self.scorer.record_feedback(catalyst_id, 'negative')

                    # Acknowledge
                    self._answer_callback(callback_id, "👎 Got it! I'll show fewer like this")
                    self.stats['feedback_received'] += 1

                elif action == 'mute_type':
                    catalyst_id = int(value)
                    self.scorer.record_feedback(catalyst_id, 'mute_type')

                    # Acknowledge
                    self._answer_callback(callback_id, "🔇 Type muted successfully")
                    self.stats['feedback_received'] += 1

            else:
                logger.warning(f"Invalid callback data format: {callback_data}")

        except Exception as e:
            logger.error(f"Error handling callback: {e}")

    def _answer_callback(self, callback_id: str, text: str):
        """Send answer to callback query (shows popup in Telegram)"""
        try:
            requests.post(
                f"{self.notifier.base_url}/answerCallbackQuery",
                json={
                    'callback_query_id': callback_id,
                    'text': text,
                    'show_alert': False
                },
                timeout=10
            )
        except Exception as e:
            logger.error(f"Error answering callback: {e}")


def main():
    """Main entry point"""
    # Setup logging
    logger.remove()
    logger.add(
        sys.stdout,
        format="<green>{time:YYYY-MM-DD HH:mm:ss}</green> | <level>{level: <8}</level> | <level>{message}</level>",
        level="INFO"
    )
    logger.add(
        "data/logs/daemon.log",
        rotation="10 MB",
        retention="30 days",
        level="INFO"
    )
    
    logger.info("=" * 60)
    logger.info("CATALYST DETECTOR - AUTONOMOUS DAEMON")
    logger.info("=" * 60)
    
    # Initialize database
    logger.info("Initializing database...")
    db.create_tables()
    
    # Create and start daemon
    daemon = CatalystDaemon()
    daemon.start()


if __name__ == "__main__":
    main()
