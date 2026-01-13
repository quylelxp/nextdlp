import re
from temporalio import activity
from workers.types import RegexFilterInput

# High-confidence regex patterns for semantic filtering
# We group them to provide context on what kind of violation it likely is.
SEMANTIC_REGEX_MAP = {
    # --- IDENTITY ---
    "EMAIL_ADDRESS": r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b",
    # US SSN: 000-00-0000
    "US_SSN": r"\b(?!000|666|9\d{2})\d{3}-(?!00)\d{2}-(?!0000)\d{4}\b",
    # Phone (North America loosely): +1-555-555-5555, (555) 555-5555, 555-555-5555
    "PHONE_NUMBER": r"\b(?:\+?1[-. ]?)?\(?([0-9]{3})\)?[-. ]?([0-9]{3})[-. ]?([0-9]{4})\b",
    # IPv4 Address (excluding 0.0.0.0 and local)
    "IPV4_ADDRESS": r"\b(?:(?:25[0-5]|2[0-4][0-9]|[01]?[0-9][0-9]?)\.){3}(?:25[0-5]|2[0-4][0-9]|[01]?[0-9][0-9]?)\b",
    # --- FINANCIAL ---
    # Credit Card (Visa, MasterCard, Amex, Discover) - Basic 13-19 digits check with separators
    "CREDIT_CARD": r"\b(?:\d{4}[ -]?){3}\d{4}\b|\b\d{4}[ -]?\d{6}[ -]?\d{5}\b",
    # IBAN (Generic format: 2 letters + 2 digits + up to 30 alphanumeric)
    "IBAN_CODE": r"\b[A-Z]{2}\d{2}[A-Z0-9]{4,30}\b",
    # Bitcoin Address
    "CRYPTO_BTC": r"\b(bc1|[13])[a-zA-HJ-NP-Z0-9]{25,39}\b",
    # --- TECHNICAL SECRETS ---
    # AWS Access Key ID
    "AWS_ACCESS_KEY": r"\b(AKIA|ASIA)[0-9A-Z]{16}\b",
    # Generic Private Key Header
    "PRIVATE_KEY_HEADER": r"-----BEGIN [A-Z ]+ PRIVATE KEY-----",
    # Google API Key
    "GOOGLE_API_KEY": r"\bAIza[0-9A-Za-z\\-_]{35}\b",
    # Slack Token
    "SLACK_TOKEN": r"\bxox[baprs]-([0-9a-zA-Z]{10,48})\b",
    # Generic 'Bearer' token pattern (high recall, maybe noisy but safe)
    "BEARER_TOKEN": r"Bearer\s+[a-zA-Z0-9\-\._~\+\/]{20,}",
}


@activity.defn
async def filter_regex(input: RegexFilterInput) -> str:
    """
    Scans content for high-confidence regex patterns (PII, Secrets).
    Returns concatenated matches with context lines, or empty string if no matches.
    """
    try:
        with open(input.content_path, "r", encoding="utf-8", errors="ignore") as f:
            content = f.read()
    except Exception as e:
        activity.logger.error(f"Failed to read file for regex scan: {str(e)}")
        return ""

    found_matches = []

    # We want to return unique matches to avoid duplication in the prompt
    # set of (category, matched_string)
    unique_findings = set()

    for category, pattern in SEMANTIC_REGEX_MAP.items():
        matches = re.finditer(pattern, content)
        for match in matches:
            match_str = match.group()
            # Basic validation to reduce noise (e.g. IPs like 1.2.3.4 are technically valid but often version numbers)
            if category == "IPV4_ADDRESS" and match_str.startswith("127.0"):
                continue

            if (category, match_str) not in unique_findings:
                unique_findings.add((category, match_str))

                # Get some context (line containing the match)
                start, end = match.span()
                # Find line boundaries
                line_start = content.rfind("\n", 0, start) + 1
                line_end = content.find("\n", end)
                if line_end == -1:
                    line_end = len(content)

                context_line = content[line_start:line_end].strip()
                # Truncate context if too long
                if len(context_line) > 200:
                    context_line = context_line[:200] + "..."

                found_matches.append(
                    f"[REGEX MATCH: {category}] Found: '{match_str}' in line: '{context_line}'"
                )

    if not found_matches:
        activity.logger.info("No regex matches found.")
        return ""

    activity.logger.info(f"Found {len(found_matches)} regex matches.")

    # Extract document header for context (first 2000 chars)
    header_context = content[:2000]
    if len(content) > 2000:
        header_context += "\n...[Remaining content truncated]..."

    # Return formatted block for the Juror that includes global context + specific findings
    return (
        "DOCUMENT CONTEXT (First 2000 characters):\n"
        "--------------------------------------------------\n"
        f"{header_context}\n"
        "--------------------------------------------------\n\n"
        "SPECIFIC FINDINGS (High-Confidence Regex):\n"
        "The following high-confidence patterns were detected via regex:\n\n"
        + "\n".join(found_matches)
    )
