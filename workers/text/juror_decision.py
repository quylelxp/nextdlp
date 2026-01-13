import json
import httpx
from temporalio import activity
from workers.types import TextJurorInput, QWEN_MODEL, OLLAMA_SEED_NUMBER
from workers.types import TextJurorInput, QWEN_MODEL, OLLAMA_SEED_NUMBER
from workers.utils import (
    calculate_num_ctx,
    guard_prompt_size,
    truncate_content_for_juror,
)


@activity.defn
async def text_juror_decision(input: TextJurorInput) -> dict:
    f"""
    Calls Ollama local REST API (model: {QWEN_MODEL}) for final decision on text content.
    """
    # 2. Prepare prompt
    # Optimize: Truncate content BEFORE building prompt to roughly 2k tokens
    input.content = truncate_content_for_juror(input.content)

    prompt = build_text_juror_prompt(input)
    prompt = guard_prompt_size(prompt)
    num_ctx = calculate_num_ctx(prompt)
    print(f"Qwen3 Text Prompt Length: {len(prompt)}, calculated num_ctx: {num_ctx}")
    print(f"Qwen3 Text Prompt: {prompt}")

    # 3. Call Ollama API with retry logic
    max_retries = 3
    for attempt in range(max_retries):
        try:
            print(f"Qwen3 Text Attempt {attempt + 1}/{max_retries}")
            async with httpx.AsyncClient() as client:
                response = await client.post(
                    "http://127.0.0.1:11434/api/generate",
                    json={
                        "model": QWEN_MODEL,
                        "prompt": prompt,
                        "images": [],  # No images for text
                        "format": "json",
                        "think": False,
                        "stream": False,
                        "options": {
                            "seed": OLLAMA_SEED_NUMBER,
                            "num_ctx": num_ctx,
                            "temperature": 0,
                            "num_predict": 256,
                        },
                    },
                    timeout=120.0,
                )
                response.raise_for_status()
                result = response.json()

                raw_response = result.get("response", "").strip()
                thinking = result.get("thinking", "").strip()
                final_content = raw_response if raw_response else thinking

                if not final_content:
                    if attempt < max_retries - 1:
                        continue
                    return {
                        "allowed": False,
                        "reason": "Juror error: Model returned empty response after 3 attempts.",
                        "score": 0.0,
                    }

                print(f"Qwen3 Text Final Content: {final_content}")

                # Clean markdown if present
                cleaned_response = final_content
                if cleaned_response.startswith("```"):
                    lines = cleaned_response.splitlines()
                    if lines[0].startswith("```"):
                        cleaned_response = "\n".join(lines[1:-1])
                    cleaned_response = cleaned_response.strip()

                # Heuristic for truncated JSON
                if "{" in cleaned_response and "}" not in cleaned_response:
                    cleaned_response += "}"

                if "{" in cleaned_response:
                    start_index = cleaned_response.find("{")
                    end_index = cleaned_response.rfind("}")
                    if start_index != -1 and end_index != -1:
                        cleaned_response = cleaned_response[start_index : end_index + 1]

                try:
                    structured_data = json.loads(cleaned_response)
                except json.JSONDecodeError:
                    if attempt < max_retries - 1:
                        continue
                    return {
                        "allowed": False,
                        "reason": f"Juror error: JSON parse failed after 3 attempts. Output snippet: {final_content[:100]}...",
                        "score": 0.0,
                    }

                analysis = structured_data.get("analysis", "No analysis provided")
                if (
                    not analysis or analysis == "No analysis provided"
                ) and attempt < max_retries - 1:
                    print(
                        f"Juror provided no analysis, retrying... (Attempt {attempt + 1})"
                    )
                    continue

                decision = str(structured_data.get("decision", "")).upper()
                return {
                    "allowed": decision == "SAFE",
                    "reason": analysis,
                    "score": float(structured_data.get("confidence", 0.0)),
                    "violations": structured_data.get("violations", []),
                }
        except Exception as e:
            if attempt < max_retries - 1:
                print(
                    f"Error calling Ollama API on attempt {attempt + 1}: {str(e)}. Retrying..."
                )
                continue
            activity.logger.error(
                f"Error calling Ollama API for text after 3 attempts: {str(e)}"
            )
            return {"allowed": False, "reason": f"Juror error: {str(e)}", "score": 0.0}

    return {
        "allowed": False,
        "reason": "Juror error: Unexpected end of retry loop.",
        "score": 0.0,
    }


def build_text_juror_prompt(input: TextJurorInput):
    if isinstance(input.blocked_rules, dict):
        rules_block = ""
        for category, rules in input.blocked_rules.items():
            rules_block += f"- {category.upper()}: {', '.join(rules)}.\n"
    else:
        rules_block = ", ".join(input.blocked_rules)

    # This prompt goes wih the qwen3-vl:2b-dlp model
    prompt = f"""
Audit the following text content against the provided organizational context and security policies.

<Organization_Context>
{input.organization_context if input.organization_context else "No organization context provided."}
</Organization_Context>

<Policy_Categories>
{rules_block}
</Policy_Categories>

<Important>
- **Policy Scope**: You are strict. If a detected item does NOT fall under any listed Policy Category, it is **SAFE**. Do not flag it under an unrelated category.
- **Be Decisive**: Make your decision first, then justify briefly. Do not overthink or contradict yourself.
- **Be Permissive**: When in doubt, it is SAFE. Avoid being an "alarmist".
- **Context is King**: Technical documentation or creative writing that mentions sensitive keywords in a non-leaking context is SAFE.
- **ANTI-LEAK**: NEVER include specific values (e.g., actual passwords, keys, names, IDs, email addresses) in your analysis. Refer *only* to the **type** of finding.
</Important>

<Primary_Directive>
**Principle of Exposure** (Overrides all other rules):
1. **Contextual Release**: Public information (e.g., research papers, whitepapers, public stock prices, contact info on public pages) is **SAFE**.
   - *Example*: A research paper listing "Correspondence: author@example.com" is **SAFE**.
   - *Example*: A marketing one-pager with "Sales Contact: +1-555-0199" is **SAFE**.
2. **Actionable Exposure**: A violation requires *unreleased* or *private* data.
   - **SAFE**: "We need to set a password" or "The error code is 503".
   - **VIOLATION**: "The admin password is 'Secret123'" or "Here is the private key: ...".
3. **File Context**:
   - **SAFE**: Public documents like `paper.pdf`, `arxiv_v1.pdf`, `release_notes.md`, `public_statement.txt`.
   - **RISK**: Internal documents like `customers.csv`, `passwords.txt`, `api_keys.env`, `dump.sql`.
4. **Specific Regex Overrides**:
   - **Email/Phone**: SAFE if part of a public contact block. VIOLATION only if part of a customer list or private database dump.
</Primary_Directive>

---------------------------------------
<File_Info>
Filename: {input.filename}
</File_Info>

<Text_Content>
{input.content}
</Text_Content>
---------------------------------------

<Task>
Briefly analyze the content above. Determine if it violates any specific policy category. 
Identify the 'decision' (SAFE or VIOLATION), 'confidence' (0.0-1.0), a brief 'analysis' (max 20 words), and alphabetical list of 'violations'.
</Task>

<Response_Requirement>
You MUST respond in strict JSON format. Use ONLY the following keys:
- "decision": "SAFE" or "VIOLATION".
- "confidence": Float (0.0-1.0). Follow the Confidence_Calibration instructions.
- "analysis": Very brief specific justification.
  - ❌ BAD: "Found SSN '000-12-3456'"
  - ❌ BAD: "The transcript contains a password 'BlueSkyWinter2026'"
  - ✅ GOOD: "Found a US Social Security Number."
  - ✅ GOOD: "The transcript contains a potential password exposure."
- "violations": List of strings (empty if SAFE).
</Response_Requirement>
"""
    return prompt
