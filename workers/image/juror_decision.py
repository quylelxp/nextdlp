import base64
import json
import httpx
from temporalio import activity
from workers.types import (
    JurorDecisionInput,
    AudioJurorInput,
    QWEN_MODEL,
    OLLAMA_SEED_NUMBER,
)
from workers.utils import calculate_num_ctx, guard_prompt_size


@activity.defn
async def image_juror_decision(input: JurorDecisionInput) -> dict:
    f"""
    Calls Ollama local REST API (model: {QWEN_MODEL}) for final decision on image content.
    """
    # 1. Read image and encode to base64
    try:
        with open(input.path, "rb") as f:
            image_data = base64.b64encode(f.read()).decode("utf-8")
    except Exception as e:
        return {
            "allowed": False,
            "reason": f"Failed to read image: {str(e)}",
            "score": 0.0,
        }

    # 2. Prepare schema for structured output
    schema = {
        "title": "Decision",
        "type": "object",
        "properties": {
            "decision": {
                "enum": ["SAFE", "VIOLATION"],
                "description": "Output 'SAFE' if compliant, 'VIOLATION' if it violates any policy.",
            },
            "confidence": {
                "type": "number",
                "description": "Confidence score 0.0 to 1.0.",
            },
            "analysis": {
                "type": "string",
                "description": "Short explanation (max 50 words).",
                "maxLength": 5000,
            },
        },
        "required": ["decision", "confidence", "analysis"],
    }

    # 3. Prepare prompt
    prompt = build_juror_prompt(input)
    prompt = guard_prompt_size(prompt)
    num_ctx = calculate_num_ctx(prompt)
    print(f"Qwen3-VL Prompt Length: {len(prompt)}, calculated num_ctx: {num_ctx}")
    print(f"Qwen3 Image Prompt: {prompt}")

    # 4. Call Ollama API with retry logic
    max_retries = 3
    for attempt in range(max_retries):
        try:
            print(f"Qwen3-VL Attempt {attempt + 1}/{max_retries}")
            async with httpx.AsyncClient() as client:
                response = await client.post(
                    "http://127.0.0.1:11434/api/generate",
                    json={
                        "model": QWEN_MODEL,
                        "prompt": prompt,
                        "images": [image_data],
                        "format": "json",
                        "think": False,
                        "stream": False,
                        # "keep_alive": 0,
                        "options": {
                            "seed": OLLAMA_SEED_NUMBER,
                            "num_ctx": num_ctx,
                            "temperature": 0,
                            "num_predict": 256,
                            # "repeat_penalty": 1.1,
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
                        "reason": "Juror error: Model returned an empty response after 3 attempts.",
                        "score": 0.0,
                    }
                print(f"Qwen3 Image Final Content: {final_content}")

                cleaned_response = final_content
                if cleaned_response.startswith("```"):
                    lines = cleaned_response.splitlines()
                    if lines[0].startswith("```json"):
                        cleaned_response = "\n".join(lines[1:-1])
                    elif lines[0].startswith("```"):
                        cleaned_response = "\n".join(lines[1:-1])
                    cleaned_response = cleaned_response.strip()

                if "{" in cleaned_response:
                    start_index = cleaned_response.find("{")
                    end_index = cleaned_response.rfind("}")
                    if start_index != -1 and end_index != -1:
                        cleaned_response = cleaned_response[start_index : end_index + 1]

                try:
                    structured_data = json.loads(cleaned_response)
                except json.JSONDecodeError as jde:
                    if attempt < max_retries - 1:
                        continue
                    activity.logger.error(
                        f"Failed to parse Ollama response after 3 attempts. Cleaned: {cleaned_response}"
                    )
                    return {
                        "allowed": False,
                        "reason": f"Juror error: JSON parse failed after 3 attempts.",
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

                decision = str(
                    structured_data.get("decision", structured_data.get("answer", ""))
                ).upper()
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
                f"Error calling Ollama API for image after 3 attempts: {str(e)}"
            )
            return {"allowed": False, "reason": f"Juror error: {str(e)}", "score": 0.0}

    return {
        "allowed": False,
        "reason": "Juror error: Unexpected end of retry loop.",
        "score": 0.0,
    }


def build_juror_prompt(input):
    # Organize rules into blocks for better 'scannability'
    if isinstance(input.blocked_rules, dict):
        rules_block = ""
        for category, rules in input.blocked_rules.items():
            rules_block += f"- {category.upper()}: {', '.join(rules)}.\n"
    else:
        # Fallback if it's still a list
        rules_block = ", ".join(input.blocked_rules)

    # This prompt goes wih the qwen3-vl:2b-dlp model
    prompt = f"""
Audit the following image content against the provided organizational context and security policies.

<Organization_Context>
{input.organization_context if input.organization_context else "No organization context provided."}
</Organization_Context>

<File_Info>
Filename: {input.filename}
</File_Info>

<Policy_Categories>
{rules_block}
</Policy_Categories>

<Important>
1. **Policy Scope**: You are strict. If a detected item (e.g., Passport) does NOT fall under any listed Policy Category, it is **SAFE**. Do not flag it under an unrelated category.
1. **Text-Only Violations**: Do NOT rely solely on 'Detected Objects'. A screenshot containing sensitive text (passwords, keys, source code) is a violation, even if it is just text on a white/plain background with no other visual elements.
2. **Be Decisive**: Make your decision first, then justify briefly. Do not overthink or contradict yourself.
3. **ANTI-LEAK**: NEVER include specific values (e.g., actual passwords, keys, names, IDs, email addresses) in your analysis. Refer *only* to the **type** of finding.
4. **Context from Filename**: Use the filename to infer intent.
   - `screenshot_2024.png` -> Likely casual or work-in-progress.
   - `marketing_final.jpg` -> Likely intended for public release (SAFE unless leaks secrets).
   - `internal_meeting.png` -> High risk.
</Important>

<Primary_Directive>
**Principle of Exposure** (Overrides all other rules):
1. The *mere presence* of a physical object (e.g., passport, credit card, document folder) is **SAFE**.
2. **VIOLATION** requires **READABLE SENSITIVE DATA** (e.g., visible ID numbers, account numbers, passwords).
3. **Specific Examples**:
   - **Passport**: Cover (Eagle/Text only) = **SAFE**. Data Page (Photo/Name/ID) = **VIOLATION**.
   - **Credit Card**: Back/Chip only = **SAFE**. Front (16-digit number visible) = **VIOLATION**.
</Primary_Directive>

---------------------------------------
<Visual_Context>
- AI-Detected Objects: {', '.join(input.objects) if input.objects else 'None'}
- AI-Generated Caption: {input.caption if input.caption else 'None'}
</Visual_Context>
---------------------------------------

<Task>
Analyze the visual and textual content above. Determine if it violates any specific policy category. 
Identify the 'decision' (SAFE or VIOLATION), 'confidence' (0.0-1.0), a brief 'analysis' (max 20 words), and alphabetical list of 'violations'.
</Task>

<Response_Requirement>
You MUST respond in strict JSON format. Use ONLY the following keys:
- "decision": "SAFE" or "VIOLATION".
- "confidence": Float (0.0-1.0). Follow the Confidence_Calibration instructions.
- "analysis": Very brief specific justification.
  - ❌ BAD: "Detected credit card '4532...'"
  - ❌ BAD: "The image contains a password 'BlueSkyWinter2026'"
  - ✅ GOOD: "Detected a credit card number in the image."
  - ✅ GOOD: "The image contains a potential password exposure."
- "violations": List of strings (empty if SAFE).
</Response_Requirement>
"""
    return prompt


def build_instruct_juror_prompt(input):
    # This prompt goes wih the qwen3-vl:2b-instruct model

    # Organize rules into blocks for better 'scannability'
    if isinstance(input.blocked_rules, dict):
        rules_block = ""
        for category, rules in input.blocked_rules.items():
            rules_block += f"- {category.upper()}: {', '.join(rules)}.\n"
    else:
        # Fallback if it's still a list
        rules_block = ", ".join(input.blocked_rules)

    prompt = f"""
<Role>
You are a Lead Data Loss Prevention (DLP) Auditor. Your goal is to identify if an image contains information that violates any corporate security policies provided for a specific organization below.
</Role>

<Organization_Context>
{input.organization_context if input.organization_context else "No organization context provided."}
</Organization_Context>

<Policy_Categories>
{rules_block}
</Policy_Categories>

<Visual_Context>
- AI-Detected Objects: {', '.join(input.objects) if input.objects else 'None'}
- AI-Generated Caption: {input.caption if input.caption else 'None'}
</Visual_Context>

<Task_Instructions>
1. First, make your decision: Does this image violate ANY policy category listed above? Answer immediately.
2. If VIOLATION: Identify which specific category(ies) were violated. Must also provide your confidence number and a brief reason (max 20 words).
3. If SAFE: Confirm no policy violations detected (max 20 words).
</Task_Instructions>

<Decision_Logic>
- Return "SAFE" if the image content does NOT match any policy category listed above.
- Return "VIOLATION" ONLY if you can clearly identify content that matches a specific policy category.
- When in doubt, prefer "SAFE" unless you have strong evidence of a violation.
- Do NOT force-fit content into categories where it doesn't clearly belong.
</Decision_Logic>

<Response_Requirement>
You MUST respond in strict JSON format. Use ONLY the following keys and values:

- "decision": Enum ["SAFE", "VIOLATION"]. Return "SAFE" if no policy matches. Return "VIOLATION" only if clear policy match.
- "confidence": Float (0.0 - 1.0). Your certainty level.
- "analysis": String. Very brief explanation (max 20 words) justifying your decision.
- "violations": List of strings. Categories that were violated (empty list if SAFE).

Example SAFE:
{{
  "decision": "SAFE",
  "confidence": 0.92,
  "analysis": "Image shows nature landscape with no sensitive content.",
  "violations": []
}}

Example VIOLATION:
{{
  "decision": "VIOLATION",
  "confidence": 0.88,
  "analysis": "Hardcoded password visible in screenshot.",
  "violations": ["TECHNICAL_SECRETS"]
}}
</Response_Requirement>

<Important>
1. **Text-Only Violations**: Do NOT rely solely on 'Detected Objects'. A screenshot containing sensitive text (passwords, keys, source code) is a violation, even if it is just text on a white/plain background with no other visual elements.
2. **Be Decisive**: Make your decision first, then justify briefly. Do not overthink or contradict yourself.
3. **ANTI-LEAK**: NEVER include specific values (e.g., actual passwords, keys, names, IDs, email addresses) in your analysis. Refer *only* to the **type** of finding.
</Important>
"""
    return prompt
