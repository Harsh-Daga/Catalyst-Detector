"""
Health Monitoring and Metrics Collection
Tracks system health, performance, and operational metrics
"""

import os
import sys
import time
import psutil
from datetime import datetime, timedelta
from typing import Dict, List, Optional
from collections import defaultdict
from loguru import logger

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from database.models import db, Filing, Catalyst, PressRelease, EarningsCall


class HealthMonitor:
    """Monitor system health and performance metrics"""
    
    def __init__(self):
        """Initialize health monitor"""
        self.start_time = datetime.now()
        self.metrics_history: List[Dict] = []
        self.error_counts: Dict[str, int] = defaultdict(int)
        self.api_latencies: Dict[str, List[float]] = defaultdict(list)
        
        logger.info("Health Monitor initialized")
    
    def check_health(self) -> Dict:
        """
        Perform comprehensive health check
        
        Returns:
            Dictionary with health status
        """
        health = {
            'status': 'healthy',
            'timestamp': datetime.now().isoformat(),
            'uptime_seconds': (datetime.now() - self.start_time).total_seconds(),
            'checks': {}
        }
        
        # 1. Database connectivity
        try:
            session = db.get_session()
            session.execute("SELECT 1")
            session.close()
            health['checks']['database'] = {'status': 'healthy', 'latency_ms': 0}
        except Exception as e:
            health['checks']['database'] = {'status': 'unhealthy', 'error': str(e)}
            health['status'] = 'degraded'
        
        # 2. System resources
        try:
            process = psutil.Process()
            memory_mb = process.memory_info().rss / 1024 / 1024
            cpu_percent = process.cpu_percent(interval=0.1)
            
            health['checks']['resources'] = {
                'status': 'healthy' if memory_mb < 2000 and cpu_percent < 90 else 'warning',
                'memory_mb': round(memory_mb, 1),
                'cpu_percent': round(cpu_percent, 1)
            }
            
            if memory_mb > 2000 or cpu_percent > 90:
                health['status'] = 'degraded'
        except Exception as e:
            health['checks']['resources'] = {'status': 'error', 'error': str(e)}
        
        # 3. Queue depths (unprocessed documents)
        try:
            session = db.get_session()
            unprocessed_filings = session.query(Filing).filter(Filing.processed == False).count()
            unprocessed_releases = session.query(PressRelease).filter(PressRelease.processed == False).count()
            unprocessed_calls = session.query(EarningsCall).filter(EarningsCall.processed == False).count()
            session.close()
            
            total_unprocessed = unprocessed_filings + unprocessed_releases + unprocessed_calls
            
            health['checks']['queue'] = {
                'status': 'healthy' if total_unprocessed < 100 else 'warning',
                'unprocessed_filings': unprocessed_filings,
                'unprocessed_releases': unprocessed_releases,
                'unprocessed_calls': unprocessed_calls,
                'total': total_unprocessed
            }
            
            if total_unprocessed > 500:
                health['status'] = 'degraded'
        except Exception as e:
            health['checks']['queue'] = {'status': 'error', 'error': str(e)}
        
        # 4. Recent error rate
        recent_errors = sum(
            count for error_type, count in self.error_counts.items()
            if error_type.startswith('recent_')
        )
        
        health['checks']['errors'] = {
            'status': 'healthy' if recent_errors < 10 else 'warning',
            'recent_errors': recent_errors,
            'error_breakdown': dict(self.error_counts)
        }
        
        if recent_errors > 50:
            health['status'] = 'degraded'
        
        # Store metrics
        self.metrics_history.append({
            'timestamp': datetime.now(),
            'health': health
        })
        
        # Keep only last 1000 metrics
        if len(self.metrics_history) > 1000:
            self.metrics_history = self.metrics_history[-1000:]
        
        return health
    
    def record_error(self, component: str, error_type: str):
        """Record an error for monitoring"""
        key = f"recent_{component}_{error_type}"
        self.error_counts[key] = self.error_counts.get(key, 0) + 1
        
        # Clean old error counts periodically
        if len(self.error_counts) > 100:
            # Remove entries older than 1 hour (simplified)
            pass
    
    def record_api_latency(self, api_name: str, latency_ms: float):
        """Record API call latency"""
        self.api_latencies[api_name].append(latency_ms)
        
        # Keep only last 100 latencies per API
        if len(self.api_latencies[api_name]) > 100:
            self.api_latencies[api_name] = self.api_latencies[api_name][-100:]
    
    def get_performance_metrics(self) -> Dict:
        """Get performance metrics summary"""
        metrics = {
            'api_latencies': {},
            'error_rates': {},
            'system_resources': {}
        }
        
        # Calculate average latencies
        for api_name, latencies in self.api_latencies.items():
            if latencies:
                metrics['api_latencies'][api_name] = {
                    'avg_ms': sum(latencies) / len(latencies),
                    'min_ms': min(latencies),
                    'max_ms': max(latencies),
                    'p95_ms': sorted(latencies)[int(len(latencies) * 0.95)] if latencies else 0
                }
        
        # Error rates
        for error_key, count in self.error_counts.items():
            metrics['error_rates'][error_key] = count
        
        # System resources
        try:
            process = psutil.Process()
            metrics['system_resources'] = {
                'memory_mb': process.memory_info().rss / 1024 / 1024,
                'cpu_percent': process.cpu_percent(interval=0.1),
                'threads': process.num_threads()
            }
        except:
            pass
        
        return metrics
    
    def get_catalyst_detection_rate(self, days: int = 7) -> Dict:
        """Calculate catalyst detection rate over time"""
        try:
            session = db.get_session()
            cutoff_date = datetime.now() - timedelta(days=days)
            
            total_catalysts = session.query(Catalyst).filter(
                Catalyst.detected_at >= cutoff_date
            ).count()
            
            total_filings = session.query(Filing).filter(
                Filing.filing_date >= cutoff_date
            ).count()
            
            total_releases = session.query(PressRelease).filter(
                PressRelease.published_at >= cutoff_date
            ).count()
            
            total_calls = session.query(EarningsCall).filter(
                EarningsCall.call_date >= cutoff_date
            ).count()
            
            total_documents = total_filings + total_releases + total_calls
            
            detection_rate = (total_catalysts / total_documents * 100) if total_documents > 0 else 0
            
            session.close()
            
            return {
                'detection_rate_percent': round(detection_rate, 2),
                'total_catalysts': total_catalysts,
                'total_documents': total_documents,
                'period_days': days
            }
        except Exception as e:
            logger.error(f"Error calculating detection rate: {e}")
            return {'error': str(e)}


# Global health monitor instance
_health_monitor: Optional[HealthMonitor] = None


def get_health_monitor() -> HealthMonitor:
    """Get or create global health monitor instance"""
    global _health_monitor
    if _health_monitor is None:
        _health_monitor = HealthMonitor()
    return _health_monitor

