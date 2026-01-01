# Security Policy

## Supported Versions

We release patches for security vulnerabilities. Which versions are eligible for receiving such patches depends on the CVSS v3.0 Rating:

| Version | Supported          |
| ------- | ------------------ |
| 1.0.x   | :white_check_mark: |

## Reporting a Vulnerability

We take the security of Catalyst Detector seriously. If you believe you have found a security vulnerability, please report it to us as described below.

**Please do not report security vulnerabilities through public GitHub issues.**

Instead, please report them via email to the project maintainer. You should receive a response within 48 hours. If for some reason you do not, please follow up via email to ensure we received your original message.

Please include the requested information listed below (as much as you can provide) to help us better understand the nature and scope of the possible issue:

* Type of issue (e.g. buffer overflow, SQL injection, cross-site scripting, etc.)
* Full paths of source file(s) related to the manifestation of the issue
* The location of the affected source code (tag/branch/commit or direct URL)
* Any special configuration required to reproduce the issue
* Step-by-step instructions to reproduce the issue
* Proof-of-concept or exploit code (if possible)
* Impact of the issue, including how an attacker might exploit the issue

This information will help us triage your report more quickly.

## Security Best Practices

When deploying Catalyst Detector, please follow these security best practices:

### 1. API Keys and Secrets

- **Never commit** API keys, tokens, or secrets to version control
- Use environment variables (`.env` file) for all sensitive configuration
- Rotate API keys regularly
- Use separate API keys for development and production
- Store `.env` files with restricted permissions (chmod 600)

### 2. Database Security

- Use strong, unique passwords for database access
- Enable encryption at rest for SQLite databases containing sensitive data
- Regularly backup your database
- Never expose database files in web-accessible directories

### 3. Network Security

- Run the daemon with minimal privileges (non-root user)
- Use HTTPS for all external API calls
- Validate and sanitize all external data inputs
- Implement rate limiting for API calls

### 4. Dependencies

- Regularly update dependencies using `pip install --upgrade`
- Monitor for security advisories in dependencies
- Use `pip-audit` or similar tools to scan for known vulnerabilities
- Pin dependency versions in production deployments

### 5. Telegram Bot Security

- Keep your Telegram bot token secret
- Implement user authentication (only allow specific Telegram user IDs)
- Validate all incoming messages
- Never trust user input without sanitization

### 6. Code Execution

- Be cautious with dynamic code execution (eval, exec)
- Validate file paths to prevent directory traversal
- Sanitize inputs to subprocess calls
- Use parameterized queries for database operations

### 7. Logging

- Never log sensitive information (API keys, passwords, tokens)
- Implement log rotation to prevent disk space exhaustion
- Secure log files with appropriate permissions
- Monitor logs for suspicious activity

### 8. Production Deployment

- Use virtual environments to isolate dependencies
- Run services with minimal required permissions
- Implement monitoring and alerting
- Have an incident response plan
- Regular security audits of configuration and code

## Known Security Considerations

### API Rate Limits

This application makes calls to multiple external APIs. Ensure you:
- Respect rate limits to avoid service disruption
- Implement exponential backoff for retries
- Cache responses when appropriate

### Data Storage

The application stores:
- Company information and financial data
- Catalyst events and outcomes
- Price and volume data

Ensure compliance with applicable data protection regulations.

### Third-Party Services

The application integrates with:
- Financial data providers (FMP, Yahoo Finance, Alpha Vantage)
- Social media platforms (StockTwits, Twitter)
- News aggregators
- Telegram messaging

Each service has its own security considerations and terms of service.

## Security Updates

Security updates will be released as patch versions and documented in the CHANGELOG.md file. Users should subscribe to repository releases to stay informed of security updates.

## Attribution

We appreciate the security research community and will acknowledge reporters in our release notes (with permission).
