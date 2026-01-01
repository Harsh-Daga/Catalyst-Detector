# Contributing to Catalyst Detector

First off, thank you for considering contributing to Catalyst Detector! 🎉

## 📋 Table of Contents

- [Code of Conduct](#code-of-conduct)
- [How Can I Contribute?](#how-can-i-contribute)
- [Development Setup](#development-setup)
- [Pull Request Process](#pull-request-process)
- [Style Guidelines](#style-guidelines)

## 📜 Code of Conduct

This project adheres to the Contributor Covenant [Code of Conduct](CODE_OF_CONDUCT.md). By participating, you are expected to uphold this code.

## 🤝 How Can I Contribute?

### Reporting Bugs

Before creating bug reports, please check existing issues. When creating a bug report, include:

- **Clear title and description**
- **Steps to reproduce** the behavior
- **Expected vs actual behavior**
- **Environment details** (OS, Python version, etc.)
- **Log files** if applicable

### Suggesting Enhancements

Enhancement suggestions are tracked as GitHub issues. Include:

- **Clear use case** - why is this needed?
- **Detailed description** of the proposed functionality
- **Possible implementation** approach (optional)

### Pull Requests

1. Fork the repo and create your branch from `main`
2. Add tests for any new functionality
3. Ensure the test suite passes
4. Update documentation as needed
5. Follow the style guidelines below

## 🔧 Development Setup

```bash
# Fork and clone
git clone https://github.com/YOUR_USERNAME/catalyst-detector.git
cd catalyst-detector

# Create virtual environment
python3 -m venv venv
source venv/bin/activate

# Install dev dependencies
pip install -r requirements-dev.txt

# Install pre-commit hooks
pre-commit install
```

## 🔄 Pull Request Process

1. **Update Documentation**: README, docstrings, comments
2. **Add Tests**: Maintain or improve code coverage
3. **Follow Style Guide**: Run linters before submitting
4. **One Feature Per PR**: Keep changes focused
5. **Descriptive Commits**: Clear, concise commit messages

### Commit Message Format

```
<type>(<scope>): <subject>

<body>

<footer>
```

**Types**: `feat`, `fix`, `docs`, `style`, `refactor`, `test`, `chore`

**Example**:
```
feat(collector): add support for 13D filings

- Parse beneficial ownership reports
- Extract key stakeholders
- Add database schema

Closes #123
```

## 🎨 Style Guidelines

### Python Code Style

- Follow [PEP 8](https://pep8.org/)
- Use [Black](https://black.readthedocs.io/) for formatting
- Use [isort](https://pycqa.github.io/isort/) for import sorting
- Maximum line length: 100 characters
- Use type hints where possible

```bash
# Format code
black src/
isort src/

# Check style
flake8 src/
pylint src/
mypy src/
```

### Documentation Style

- Use Google-style docstrings
- Include parameter types and return types
- Add usage examples for public APIs

```python
def detect_catalysts(filing: Filing, threshold: float = 60.0) -> List[Catalyst]:
    """
    Detect investment catalysts from SEC filing.

    Args:
        filing: SEC filing to analyze
        threshold: Minimum score for alerting (default: 60.0)

    Returns:
        List of detected Catalyst objects

    Example:
        >>> detector = CatalystDetector()
        >>> catalysts = detector.detect_catalysts(filing)
        >>> print(f"Found {len(catalysts)} catalysts")
    """
    pass
```

### Testing Guidelines

- Write unit tests for all new functionality
- Aim for >80% code coverage
- Use pytest fixtures for common setup
- Mock external API calls

```bash
# Run tests
pytest tests/

# Run with coverage
pytest --cov=src tests/

# Run specific test
pytest tests/test_detector.py::test_detect_earnings_beat
```

## 🌟 Areas for Contribution

### High Priority

- 🌐 **Additional Data Sources**: New free APIs, scrapers
- 🧪 **Test Coverage**: Unit tests, integration tests
- 📊 **Visualization**: Web dashboard, charts
- 🔧 **Performance**: Optimization, caching

### Medium Priority

- 🧠 **ML Improvements**: Better classification, NER
- 📝 **Documentation**: Tutorials, guides
- 🌍 **Internationalization**: Non-US markets
- 🔌 **Integrations**: Discord, Slack, webhooks

### Good First Issues

Look for issues labeled `good first issue` - these are great for newcomers!

## 📬 Questions?

- **General Questions**: [GitHub Discussions](https://github.com/yourusername/catalyst-detector/discussions)
- **Bug Reports**: [GitHub Issues](https://github.com/yourusername/catalyst-detector/issues)
- **Security Issues**: Email security@example.com

## 🙏 Thank You!

Your contributions make open source amazing. Every PR, issue, and suggestion helps make Catalyst Detector better for everyone!
