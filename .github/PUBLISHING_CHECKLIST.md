# 📋 Publishing Checklist

Before pushing to GitHub, complete this checklist:

## ✅ Pre-Publishing Tasks

### 1. Clean Sensitive Data

- [ ] Review `.env.example` - no real API keys
- [ ] Check all code files for hardcoded secrets
- [ ] Verify `.gitignore` is comprehensive
- [ ] Run `git status` to check untracked files

### 2. Update Repository URLs

Replace `yourusername` with your actual GitHub username in:

- [ ] `README.md` - Clone URLs
- [ ] `QUICK_START.md` - Clone URLs
- [ ] `CONTRIBUTING.md` - Clone URLs
- [ ] `setup.py` - Homepage and repository URLs
- [ ] `pyproject.toml` - Project URLs

**Quick Find & Replace:**
```bash
# macOS
grep -r "yourusername" *.md setup.py pyproject.toml

# Replace manually or use:
sed -i '' 's/yourusername/YOUR_ACTUAL_USERNAME/g' README.md QUICK_START.md CONTRIBUTING.md setup.py pyproject.toml
```

### 3. Verify Data Folder

- [ ] Backup your local data: `tar -czf data_backup.tar.gz data/`
- [ ] Verify `.gitkeep` files exist in data subdirectories
- [ ] Confirm database files are git-ignored
- [ ] Check logs are git-ignored

**Test:**
```bash
git status data/
# Should only show: .gitkeep files and README.md
# Should NOT show: *.db, *.log, *.pid files
```

### 4. Documentation Review

- [ ] README.md - Clear installation instructions
- [ ] QUICK_START.md - Works for beginners
- [ ] ARCHITECTURE.md - Accurate system description
- [ ] CONTRIBUTING.md - Clear contribution process
- [ ] SECURITY.md - Security contact info updated
- [ ] CHANGELOG.md - Version 1.0.0 documented

### 5. Code Quality

- [ ] Run `make format` - Format all code
- [ ] Run `make lint` - No critical errors
- [ ] Run `make test` - All tests pass (if you have tests)
- [ ] Run `make security` - No high-severity issues
- [ ] Remove any debugging code or TODO comments

### 6. License & Attribution

- [ ] LICENSE file present (MIT)
- [ ] Copyright year is current
- [ ] Authors properly attributed
- [ ] Third-party licenses acknowledged (if any)

## 🚀 Publishing Steps

### 1. Initialize Git Repository

```bash
# If not already initialized
git init
git add .
git commit -m "Initial commit: Catalyst Detector v1.0.0"
```

### 2. Create GitHub Repository

1. Go to https://github.com/new
2. Name: `catalyst-detector`
3. Description: "AI-powered stock catalyst detection system"
4. Public repository
5. **Do NOT** initialize with README (you already have one)
6. Click "Create repository"

### 3. Push to GitHub

```bash
# Add remote
git remote add origin https://github.com/YOUR_USERNAME/catalyst-detector.git

# Push code
git branch -M main
git push -u origin main

# Push tags (if any)
git tag v1.0.0
git push origin v1.0.0
```

### 4. Configure Repository Settings

On GitHub repository page:

- [ ] Add topics: `python`, `stocks`, `ai`, `finance`, `catalyst-detection`, `telegram-bot`
- [ ] Enable Issues
- [ ] Enable Discussions (recommended)
- [ ] Set up branch protection for `main` (optional)
- [ ] Add repository description
- [ ] Add website URL (if you have one)

### 5. Create Initial Release

1. Go to "Releases" → "Create a new release"
2. Tag: `v1.0.0`
3. Title: "Catalyst Detector v1.0.0"
4. Description: Copy from CHANGELOG.md
5. Attach any binaries (optional)
6. Click "Publish release"

### 6. Post-Publishing Tasks

- [ ] Test clone on a fresh machine/directory
- [ ] Verify README renders correctly on GitHub
- [ ] Check all links work (documentation, badges, etc.)
- [ ] Enable GitHub Actions (if you created workflows)
- [ ] Set up issue templates
- [ ] Pin important issues or discussions

## 🎯 Optional Enhancements

### GitHub Features

- [ ] Add GitHub Actions for CI/CD
- [ ] Set up Dependabot for dependency updates
- [ ] Add CodeQL security scanning
- [ ] Create GitHub Pages for documentation
- [ ] Add status badges (build, coverage, etc.)

### Package Distribution

- [ ] Publish to PyPI: `python setup.py sdist bdist_wheel && twine upload dist/*`
- [ ] Build and push Docker image to Docker Hub
- [ ] Create Homebrew formula (macOS users)
- [ ] Submit to awesome lists (awesome-python, awesome-finance)

### Community Building

- [ ] Share on Reddit: r/python, r/algotrading, r/stocks
- [ ] Tweet announcement with hashtags
- [ ] Post on Hacker News
- [ ] Write blog post or tutorial
- [ ] Create demo video

### Documentation

- [ ] Deploy docs to Read the Docs
- [ ] Create tutorial videos
- [ ] Add more examples
- [ ] Create FAQ section
- [ ] Add troubleshooting guide

## ⚠️ Pre-Publish Security Audit

Run these commands to verify no secrets are committed:

```bash
# Check for potential secrets
grep -r "sk-" . --exclude-dir=venv --exclude-dir=.git
grep -r "gsk_" . --exclude-dir=venv --exclude-dir=.git
grep -r "AIza" . --exclude-dir=venv --exclude-dir=.git

# Check .env is ignored
git status .env
# Should say: "nothing to commit"

# Verify .gitignore works
git status --ignored | grep data/
# Should show data/ files as ignored

# Final check
git status
# Should not show any sensitive files
```

## ✅ Final Checklist

Before you push:

- [ ] All sensitive data removed
- [ ] All URLs updated with real username
- [ ] Data folder properly ignored
- [ ] Documentation reviewed and accurate
- [ ] Code formatted and linted
- [ ] License file present
- [ ] No TODO or FIXME in production code
- [ ] Backup created of local data

## 🎉 Ready to Publish!

Once all items are checked:

```bash
git push -u origin main
git tag v1.0.0
git push origin v1.0.0
```

**Congratulations on your open-source release!** 🚀
