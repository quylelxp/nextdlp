def calculate_num_ctx(prompt: str, min_ctx: int = 8192, max_ctx: int = 256000) -> int:
    """
    Dynamically calculate num_ctx based on prompt length.
    Heuristic: 1 token is roughly 2-4 characters.
    We use a conservative multiplier for long prompts.
    """
    # 1 token per 3 characters is a standard average (including code/data)
    # Using 2 characters per token to be extra safe for long contexts
    estimated_tokens = len(prompt) // 2

    # Add buffer for model output (2048 tokens for thinking/json)
    required_ctx = estimated_tokens + 2048

    # Start from min_ctx (8k is a better floor for modern 128k+ models)
    if required_ctx <= min_ctx:
        return min_ctx

    # Cap at max_ctx
    if required_ctx >= max_ctx:
        return max_ctx

    return required_ctx


def guard_prompt_size(prompt: str, max_tokens: int = 256000) -> str:
    """
    Guard the prompt to not exceed the maximum context size by truncating it if necessary.
    """
    # Using 2 characters per token as a very safe upper bound for character count
    max_chars = max_tokens * 2

    if len(prompt) > max_chars:
        warning = f"\n\n[WARNING: Input was truncated at {max_tokens} tokens to protect system memory]\n"
        # Truncate content but keep the bottom instructions intact if possible
        return prompt[: max_chars - len(warning)] + warning

    return prompt


def truncate_content_for_juror(content: str, max_chars: int = 6000) -> str:
    """
    Truncates content to a manageable size for the Juror to ensure low latency.
    Keeps the most relevant parts (usually the beginning).
    """
    if len(content) <= max_chars:
        return content

    truncated = content[:max_chars]
    truncated += f"\n\n[...Truncated {len(content) - max_chars} characters to optimize performance...]"
    return truncated
