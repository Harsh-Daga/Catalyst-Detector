#!/usr/bin/env python3
"""
Health Check Script
Check system health and metrics
"""

import os
import sys
import json
from datetime import datetime

# Add src to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'src'))

from utils.monitoring import get_health_monitor
from utils.cache import get_cache_manager
from utils.rate_limiter import get_rate_limiter
from database.models import db


def main():
    """Run health check"""
    print("=" * 60)
    print("CATALYST DETECTOR - HEALTH CHECK")
    print("=" * 60)
    print()
    
    # 1. Health Monitor
    print("1. System Health:")
    print("-" * 60)
    monitor = get_health_monitor()
    health = monitor.check_health()
    
    status_emoji = "✅" if health['status'] == 'healthy' else "⚠️" if health['status'] == 'degraded' else "❌"
    print(f"Overall Status: {status_emoji} {health['status'].upper()}")
    print(f"Uptime: {health['uptime_seconds']:.0f} seconds")
    print()
    
    for check_name, check_result in health['checks'].items():
        check_status = check_result.get('status', 'unknown')
        emoji = "✅" if check_status == 'healthy' else "⚠️" if check_status == 'warning' else "❌"
        print(f"  {emoji} {check_name}: {check_status}")
        if 'error' in check_result:
            print(f"    Error: {check_result['error']}")
        if 'memory_mb' in check_result:
            print(f"    Memory: {check_result['memory_mb']:.1f} MB")
        if 'cpu_percent' in check_result:
            print(f"    CPU: {check_result['cpu_percent']:.1f}%")
        if 'total' in check_result:
            print(f"    Unprocessed: {check_result['total']}")
    print()
    
    # 2. Performance Metrics
    print("2. Performance Metrics:")
    print("-" * 60)
    metrics = monitor.get_performance_metrics()
    
    if metrics.get('api_latencies'):
        print("API Latencies:")
        for api_name, latency_data in metrics['api_latencies'].items():
            print(f"  {api_name}:")
            print(f"    Avg: {latency_data['avg_ms']:.1f}ms")
            print(f"    P95: {latency_data['p95_ms']:.1f}ms")
    print()
    
    # 3. Cache Statistics
    print("3. Cache Statistics:")
    print("-" * 60)
    cache = get_cache_manager()
    cache_stats = cache.get_stats()
    for cache_name, stats in cache_stats.items():
        print(f"  {cache_name}: {stats['size']}/{stats.get('maxsize', 'unlimited')} entries")
    print()
    
    # 4. Rate Limiter Statistics
    print("4. Rate Limiter Statistics:")
    print("-" * 60)
    rate_limiter = get_rate_limiter()
    rate_stats = rate_limiter.get_stats()
    for api_name, stats in rate_stats.items():
        status = "✅" if not stats['circuit_breaker_open'] else "❌"
        print(f"  {status} {api_name}:")
        print(f"    Usage (last min): {stats['usage_last_minute']}/{stats['limit']}")
        print(f"    Available tokens: {stats['available_tokens']}")
        if stats['circuit_breaker_open']:
            print(f"    ⚠️  Circuit breaker OPEN")
        if stats['consecutive_failures'] > 0:
            print(f"    Failures: {stats['consecutive_failures']}")
    print()
    
    # 5. Catalyst Detection Rate
    print("5. Catalyst Detection Rate (last 7 days):")
    print("-" * 60)
    detection_rate = monitor.get_catalyst_detection_rate(days=7)
    if 'error' not in detection_rate:
        print(f"  Detection Rate: {detection_rate['detection_rate_percent']:.2f}%")
        print(f"  Total Catalysts: {detection_rate['total_catalysts']}")
        print(f"  Total Documents: {detection_rate['total_documents']}")
    else:
        print(f"  Error: {detection_rate['error']}")
    print()
    
    # 6. Database Connection
    print("6. Database Connection:")
    print("-" * 60)
    try:
        session = db.get_session()
        session.execute("SELECT 1")
        session.close()
        print("  ✅ Database connection: OK")
    except Exception as e:
        print(f"  ❌ Database connection: FAILED - {e}")
    print()
    
    print("=" * 60)
    print("Health check complete!")
    print("=" * 60)
    
    # Exit with appropriate code
    if health['status'] == 'healthy':
        return 0
    elif health['status'] == 'degraded':
        return 1
    else:
        return 2


if __name__ == "__main__":
    sys.exit(main())

