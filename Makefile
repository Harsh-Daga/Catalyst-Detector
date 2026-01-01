.PHONY: help install install-dev test lint format clean run daemon stop logs

help:
	@echo "Catalyst Detector - Development Commands"
	@echo ""
	@echo "Setup:"
	@echo "  make install       Install production dependencies"
	@echo "  make install-dev   Install development dependencies"
	@echo ""
	@echo "Development:"
	@echo "  make format        Format code with black and isort"
	@echo "  make lint          Run linters (flake8, pylint, mypy)"
	@echo "  make test          Run tests with coverage"
	@echo "  make clean         Clean build artifacts and cache"
	@echo ""
	@echo "Running:"
	@echo "  make run           Run single scan"
	@echo "  make daemon        Start daemon in background"
	@echo "  make stop          Stop running daemon"
	@echo "  make logs          Tail daemon logs"
	@echo ""

install:
	pip install -r requirements.txt

install-dev: install
	pip install -r requirements-dev.txt
	pre-commit install

format:
	@echo "Formatting code with black..."
	black --line-length=100 src
	@echo "Sorting imports with isort..."
	isort --profile=black --line-length=100 src
	@echo "Done!"

lint:
	@echo "Running flake8..."
	flake8 src --max-line-length=100 --extend-ignore=E203,W503
	@echo "Running pylint..."
	pylint src --max-line-length=100 --exit-zero
	@echo "Running mypy..."
	mypy src --ignore-missing-imports
	@echo "Lint complete!"

test:
	@echo "Running tests with coverage..."
	pytest tests/ -v --cov=src --cov-report=term-missing --cov-report=html
	@echo "Coverage report generated in htmlcov/"

clean:
	@echo "Cleaning up..."
	find . -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
	find . -type f -name "*.pyc" -delete
	find . -type f -name "*.pyo" -delete
	find . -type f -name "*.log" -delete
	find . -type d -name "*.egg-info" -exec rm -rf {} + 2>/dev/null || true
	rm -rf build/ dist/ .coverage htmlcov/ .pytest_cache/ .mypy_cache/
	@echo "Clean complete!"

run:
	@echo "Running single catalyst scan..."
	python src/main.py

daemon:
	@echo "Starting daemon in background..."
	@mkdir -p data/logs
	nohup python -u src/daemon.py > data/logs/daemon.log 2>&1 &
	@echo "Daemon started. PID: $$!"
	@echo "View logs: make logs"

stop:
	@echo "Stopping daemon..."
	pkill -f "python.*daemon.py" || echo "No daemon running"
	@echo "Daemon stopped."

logs:
	@echo "Tailing daemon logs (Ctrl+C to exit)..."
	tail -f data/logs/daemon.log

# Database migrations
migrate:
	@echo "Running database migrations..."
	python migrations/add_catalyst_outcomes.py
	@echo "Migration complete!"

# Initialize new installation
init: install
	@echo "Initializing Catalyst Detector..."
	@if [ ! -f .env ]; then \
		echo "Creating .env from template..."; \
		cp .env.example .env; \
		echo "⚠️  Please edit .env and add your API keys!"; \
	else \
		echo ".env already exists, skipping..."; \
	fi
	@mkdir -p data/logs data/cache
	@echo "Running initial migration..."
	make migrate
	@echo ""
	@echo "✅ Initialization complete!"
	@echo ""
	@echo "Next steps:"
	@echo "  1. Edit .env and add your API keys"
	@echo "  2. Run 'make run' for a single scan"
	@echo "  3. Run 'make daemon' to start continuous monitoring"

# Security check
security:
	@echo "Running security checks..."
	bandit -r src -ll
	@echo "Security check complete!"

# Update dependencies
update:
	@echo "Updating dependencies..."
	pip install --upgrade -r requirements.txt
	pip install --upgrade -r requirements-dev.txt
	@echo "Dependencies updated!"

# Create virtualenv
venv:
	@echo "Creating virtual environment..."
	python3 -m venv venv
	@echo "Virtual environment created!"
	@echo "Activate with: source venv/bin/activate"
