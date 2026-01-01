"""
Test cases for catalyst detection functionality
"""

import pytest
from datetime import datetime
from src.database.models import Catalyst, Company


class TestCatalystDetection:
    """Test catalyst detection and classification"""

    def test_positive_catalyst_filtering(self):
        """Test that positive catalysts are correctly identified"""
        from src.utils.intelligence import intelligence_engine

        # Create a positive catalyst
        catalyst = Catalyst(
            title="Strong Revenue Growth Beats Expectations",
            description="Company reports 45% YoY revenue growth",
            catalyst_type="REVENUE_GROWTH",
            company=Company(name="Test Corp", ticker="TEST")
        )

        # Should be identified as positive
        assert intelligence_engine._is_positive_catalyst(catalyst) == True

    def test_negative_catalyst_filtering(self):
        """Test that negative catalysts are correctly rejected"""
        from src.utils.intelligence import intelligence_engine

        # Create a negative catalyst
        catalyst = Catalyst(
            title="Accumulated Deficit of $65,879 with FY2025 Loss",
            description="Financial distress indicators present",
            catalyst_type="FINANCIAL_DISTRESS",
            company=Company(name="Distressed Corp", ticker="DIST")
        )

        # Should be identified as negative
        assert intelligence_engine._is_positive_catalyst(catalyst) == False

    def test_neutral_catalyst_with_negative_keywords(self):
        """Test that neutral catalysts with negative keywords are rejected"""
        from src.utils.intelligence import intelligence_engine

        catalyst = Catalyst(
            title="Company Reports Quarterly Losses and Deficit",
            description="Loss of $10M, accumulated deficit growing",
            catalyst_type="EARNINGS",
            company=Company(name="Test Corp", ticker="TEST")
        )

        # Should be rejected due to negative keywords
        assert intelligence_engine._is_positive_catalyst(catalyst) == False

    def test_fda_approval_positive(self):
        """Test that FDA approvals are positive catalysts"""
        from src.utils.intelligence import intelligence_engine

        catalyst = Catalyst(
            title="FDA Approves Breakthrough Drug",
            description="Regulatory approval for new treatment",
            catalyst_type="FDA_APPROVAL",
            company=Company(name="Pharma Inc", ticker="PHRM")
        )

        assert intelligence_engine._is_positive_catalyst(catalyst) == True

    def test_lawsuit_negative(self):
        """Test that lawsuits are negative catalysts"""
        from src.utils.intelligence import intelligence_engine

        catalyst = Catalyst(
            title="Company Faces Class Action Lawsuit",
            description="Investigation into accounting practices",
            catalyst_type="LAWSUIT",
            company=Company(name="Legal Corp", ticker="LEGL")
        )

        assert intelligence_engine._is_positive_catalyst(catalyst) == False


class TestCatalystScoring:
    """Test catalyst scoring logic"""

    def test_high_quality_catalyst(self):
        """Test that high-quality catalysts pass quality check"""
        from src.utils.intelligence import intelligence_engine

        catalyst = Catalyst(
            title="Apple Announces Record iPhone Sales in Q4 2024",
            description="Detailed financial results showing strong performance across all segments",
            catalyst_type="EARNINGS_BEAT",
            source="SEC",
            company=Company(name="Apple Inc", ticker="AAPL")
        )

        assert intelligence_engine._is_high_quality_catalyst(catalyst) == True

    def test_low_quality_catalyst_short_title(self):
        """Test that catalysts with very short titles are rejected"""
        from src.utils.intelligence import intelligence_engine

        catalyst = Catalyst(
            title="News",
            description="Some description",
            catalyst_type="NEWS",
            source="Unknown",
            company=Company(name="Test Corp", ticker="TEST")
        )

        assert intelligence_engine._is_high_quality_catalyst(catalyst) == False

    def test_spam_catalyst(self):
        """Test that spam catalysts are rejected"""
        from src.utils.intelligence import intelligence_engine

        catalyst = Catalyst(
            title="🚀🚀🚀 BUY NOW MOON SHOT 🚀🚀🚀",
            description="Spam content with too many emojis",
            catalyst_type="SOCIAL_MEDIA",
            source="Twitter",
            company=Company(name="Test Corp", ticker="TEST")
        )

        assert intelligence_engine._is_high_quality_catalyst(catalyst) == False


class TestCatalystDeduplication:
    """Test catalyst deduplication logic"""

    def test_similar_catalysts_detected(self):
        """Test that similar catalysts are properly deduplicated"""
        from src.utils.intelligence import intelligence_engine

        catalyst1 = Catalyst(
            title="Apple Reports Strong Q4 Earnings",
            description="Revenue beat expectations",
            catalyst_type="EARNINGS_BEAT",
            company=Company(name="Apple Inc", ticker="AAPL")
        )

        catalyst2 = Catalyst(
            title="Apple's Q4 Earnings Beat Estimates",
            description="Strong revenue performance",
            catalyst_type="EARNINGS_BEAT",
            company=Company(name="Apple Inc", ticker="AAPL")
        )

        # These should be detected as similar (>80% similarity)
        similarity = intelligence_engine._calculate_similarity(
            catalyst1.title,
            catalyst2.title
        )
        assert similarity > 0.8


# Fixtures for testing
@pytest.fixture
def sample_company():
    """Create a sample company for testing"""
    return Company(
        name="Test Corporation",
        ticker="TEST",
        sector="Technology",
        market_cap=1000000000
    )


@pytest.fixture
def sample_positive_catalyst(sample_company):
    """Create a sample positive catalyst"""
    return Catalyst(
        title="Test Corp Announces Major Partnership",
        description="Strategic partnership to expand market reach",
        catalyst_type="PARTNERSHIP",
        source="Press Release",
        company=sample_company,
        created_at=datetime.utcnow()
    )


@pytest.fixture
def sample_negative_catalyst(sample_company):
    """Create a sample negative catalyst"""
    return Catalyst(
        title="Test Corp Reports Financial Losses",
        description="Quarterly deficit and declining revenue",
        catalyst_type="FINANCIAL_DISTRESS",
        source="SEC Filing",
        company=sample_company,
        created_at=datetime.utcnow()
    )


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
