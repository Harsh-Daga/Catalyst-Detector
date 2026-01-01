#!/usr/bin/env python3
"""
Production System Check
Validates all components are ready to run
"""

import sys
import os
from pathlib import Path

print("=" * 60)
print("CATALYST DETECTOR - PRODUCTION SYSTEM CHECK")
print("=" * 60)
print()

# Colors for output
GREEN = '\033[92m'
RED = '\033[91m'
YELLOW = '\033[93m'
RESET = '\033[0m'

def check(name, test_fn):
    """Run a check and print result"""
    try:
        result = test_fn()
        if result:
            print(f"{GREEN}✓{RESET} {name}")
            return True
        else:
            print(f"{RED}✗{RESET} {name}")
            return False
    except Exception as e:
        print(f"{RED}✗{RESET} {name}: {str(e)[:50]}")
        return False

results = {}

# 1. Check Python version
def check_python():
    version = sys.version_info
    if version.major == 3 and version.minor >= 10:
        print(f"  Python {version.major}.{version.minor}.{version.micro}")
        return True
    return False

results['python'] = check("Python 3.10+", check_python)

# 2. Check .env file
def check_env():
    return Path('.env').exists()

results['env'] = check(".env file exists", check_env)

# 3. Check required .env variables
def check_env_vars():
    from dotenv import load_dotenv
    load_dotenv()

    required = ['TELEGRAM_BOT_TOKEN', 'TELEGRAM_CHAT_ID']
    missing = [v for v in required if not os.getenv(v)]

    if missing:
        print(f"  Missing: {', '.join(missing)}")
        return False

    # Check at least one LLM
    llms = ['GROQ_API_KEY', 'GEMINI_API_KEY']
    has_llm = any(os.getenv(v) for v in llms)

    if not has_llm:
        print(f"  Missing: At least one of {', '.join(llms)}")
        return False

    return True

try:
    results['env_vars'] = check("Required environment variables", check_env_vars)
except:
    results['env_vars'] = False
    print(f"{RED}✗{RESET} Required environment variables: python-dotenv not installed")

# 4. Check dependencies
def check_dependency(name, package):
    """Check if a package is installed"""
    try:
        __import__(package)
        return True
    except ImportError:
        return False

deps = {
    'SQLAlchemy': 'sqlalchemy',
    'Requests': 'requests',
    'BeautifulSoup4': 'bs4',
    'Loguru': 'loguru',
    'Groq': 'groq',
    'Transformers': 'transformers',
    'PyTorch': 'torch',
    'EdgarTools': 'edgar',
    'Tenacity': 'tenacity',
    'PSUtil': 'psutil',
}

print()
print("Dependencies:")
all_deps_ok = True
for name, package in deps.items():
    if check_dependency(name, package):
        print(f"  {GREEN}✓{RESET} {name}")
    else:
        print(f"  {RED}✗{RESET} {name}")
        all_deps_ok = False

results['dependencies'] = all_deps_ok

# 5. Check database can be initialized
def check_database():
    sys.path.insert(0, 'src')
    from database.models import db
    db.create_tables()
    return True

print()
results['database'] = check("Database initialization", check_database)

# 6. Check data directories
def check_dirs():
    dirs = ['data', 'data/logs', 'data/preferences', 'data/cache']
    for d in dirs:
        Path(d).mkdir(parents=True, exist_ok=True)
    return True

results['directories'] = check("Data directories", check_dirs)

# 7. Check Ollama (optional)
def check_ollama():
    import subprocess
    try:
        result = subprocess.run(['ollama', 'list'], capture_output=True, timeout=5)
        return result.returncode == 0
    except:
        return False

ollama_ok = check_ollama()
if ollama_ok:
    print(f"{GREEN}✓{RESET} Ollama available (optional)")
else:
    print(f"{YELLOW}○{RESET} Ollama not available (optional, will use Groq/Gemini only)")

# Summary
print()
print("=" * 60)
passed = sum(1 for v in results.values() if v)
total = len(results)

if passed == total:
    print(f"{GREEN}✓ ALL CHECKS PASSED ({passed}/{total}){RESET}")
    print()
    print("System is ready! Run: ./start.sh")
    sys.exit(0)
else:
    print(f"{RED}✗ SOME CHECKS FAILED ({passed}/{total}){RESET}")
    print()

    if not results.get('dependencies'):
        print("Install dependencies:")
        print("  python3 -m venv venv")
        print("  source venv/bin/activate")
        print("  pip install -r requirements.txt")
        print()

    if not results.get('env_vars'):
        print("Configure .env:")
        print("  cp .env.example .env")
        print("  # Edit .env and add your API keys")
        print()

    sys.exit(1)
