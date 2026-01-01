"""
Pytest configuration and shared fixtures
"""

import pytest
import os
import sys

# Add src directory to path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'src')))


@pytest.fixture(scope="session")
def test_env():
    """Set up test environment variables"""
    os.environ['TESTING'] = 'true'
    os.environ['DATABASE_URL'] = ':memory:'  # Use in-memory SQLite for tests
    yield
    os.environ.pop('TESTING', None)
    os.environ.pop('DATABASE_URL', None)


@pytest.fixture
def mock_api_responses():
    """Mock API responses for external services"""
    return {
        'fmp_price': {
            'symbol': 'TEST',
            'price': 150.50,
            'volume': 1000000,
            'changesPercentage': 2.5
        },
        'stocktwits_sentiment': {
            'sentiment': 'bullish',
            'sentiment_score': 0.75
        }
    }
