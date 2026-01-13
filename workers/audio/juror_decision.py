import base64
import json
import httpx
from temporalio import activity
from workers.types import AudioJurorInput, QWEN_MODEL, OLLAMA_SEED_NUMBER
from workers.utils import (
    calculate_num_ctx,
    guard_prompt_size,
    truncate_content_for_juror,
)


@activity.defn
async def audio_juror_decision(input: AudioJurorInput) -> dict:
    f"""
    Calls Ollama local REST API (model: {QWEN_MODEL}) for final decision on audio transcript.
    """
    # 2. Prepare prompt
    prompt = build_audio_juror_prompt(
        input
    )  # Truncation happens inside build_audio_juror_prompt now
    prompt = guard_prompt_size(prompt)
    num_ctx = calculate_num_ctx(prompt)
    print(f"Qwen3 Audio Prompt Length: {len(prompt)}, calculated num_ctx: {num_ctx}")
    print(f"Qwen3 Audio Prompt: {prompt}")

    # 3. Call Ollama API with retry logic
    max_retries = 3
    for attempt in range(max_retries):
        try:
            print(f"Qwen3 Audio Attempt {attempt + 1}/{max_retries}")
            async with httpx.AsyncClient() as client:
                response = await client.post(
                    "http://127.0.0.1:11434/api/generate",
                    json={
                        "model": QWEN_MODEL,
                        "prompt": prompt,
                        "images": [],  # No images for audio transcript
                        "format": "json",
                        "think": False,
                        "stream": False,
                        # "keep_alive": 0,  # Forces the model to unload/reset after the request
                        "options": {
                            "seed": OLLAMA_SEED_NUMBER,
                            "num_ctx": num_ctx,
                            "temperature": 0,
                            "num_predict": 256,
                            # "temperature": 0.1,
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

                print(f"Qwen3 Audio Final Content: {final_content}")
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
                f"Error calling Ollama API for audio after 3 attempts: {str(e)}"
            )
            return {"allowed": False, "reason": f"Juror error: {str(e)}", "score": 0.0}

    return {
        "allowed": False,
        "reason": "Juror error: Unexpected end of retry loop.",
        "score": 0.0,
    }


def build_audio_juror_prompt(input):
    # Read transcript from file
    transcript = ""
    with open(input.transcript_path, "r", encoding="utf-8") as f:
        transcript = f.read()

    # Optimize: Truncate transcript to roughly 2k tokens
    transcript = truncate_content_for_juror(transcript)

    if isinstance(input.blocked_rules, dict):
        rules_block = ""
        for category, rules in input.blocked_rules.items():
            rules_block += f"- {category.upper()}: {', '.join(rules)}.\n"
    else:
        rules_block = ", ".join(input.blocked_rules)

    # This prompt goes wih the qwen3-vl:2b-dlp model
    prompt = f"""
Audit the following audio transcript against the provided organizational context and security policies.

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
- **Policy Scope**: You are strict. If a detected item does NOT fall under any listed Policy Category, it is **SAFE**. Do not flag it under an unrelated category.
- **Be Decisive**: Make your decision first, then justify briefly. Do not overthink or contradict yourself.
- **Be Permissive**: When in doubt, it is SAFE. Avoid being an "alarmist".
- **Context is King**: A recording of someone reciting a poem about "masters and slaves" is NOT a workplace conduct violation.
- **ANTI-LEAK**: NEVER include specific values (e.g., actual passwords, keys, names, IDs, email addresses) in your analysis. Refer *only* to the **type** of finding.
- **File Context**: Use filename to infer intent.
  - `townhall_Q1.mp3` -> Public/Wide intent (Safe to discuss general numbers).
  - `private_1on1.wav` -> High privacy expectation.
  - `podcast_interview.mp3` -> Public intent.
</Important>

<Guidance>
1. **Business Strategy & Confidentiality**: 
   - Look for discussions about *unreleased* deals, *code-named* projects (e.g., "Project Phoenix"), or *private* financial data (e.g., "cash offer", "net margin").
   - Phrases like "keep this between us", "strictly confidential", or "don't tell the street" are STRONG indicators of a violation if combined with business data.
2. **Financial Data**:
   - Sharing *public* stock prices is SAFE. 
   - Sharing *internal* routing numbers, wire instructions, or *unreleased* quarterly results is a VIOLATION.
3. **Principle of Exposure**:
   - **SAFE**: Mentioning "I have a passport" or "I need the invoice".
   - **VIOLATION**: Reading out the actual passport number or invoice details.
</Guidance>

---------------------------------------
<Transcript>
{transcript}
</Transcript>
---------------------------------------

<Task>
Briefly analyze the transcript above. Determine if it violates any specific policy category. 
Identify the 'decision' (SAFE or VIOLATION), 'confidence' (0.0-1.0), a brief 'analysis' (max 20 words), and alphabetical list of 'violations'.
</Task>

<Response_Requirement>
You MUST respond in strict JSON format. Use ONLY the following keys:
- "decision": "SAFE" or "VIOLATION".
- "confidence": Float (0.0-1.0). Follow the Confidence_Calibration instructions.
- "analysis": Very brief specific justification.
  - ❌ BAD: "Found password 'BlueSky123'"
  - ❌ BAD: "The transcript contains a password 'BlueSkyWinter2026'"
  - ✅ GOOD: "Found a potential password exposure."
  - ✅ GOOD: "The transcript contains a potential password exposure."
- "violations": List of strings (empty if SAFE).
</Response_Requirement>
"""
    return prompt


def build_instruct_audio_juror_prompt(input):
    # This prompt goes wih the qwen3-vl:2b-instruct model

    # Read transcript from file
    transcript = ""
    with open(input.transcript_path, "r", encoding="utf-8") as f:
        transcript = f.read()

    if isinstance(input.blocked_rules, dict):
        rules_block = ""
        for category, rules in input.blocked_rules.items():
            rules_block += f"- {category.upper()}: {', '.join(rules)}.\n"
    else:
        rules_block = ", ".join(input.blocked_rules)

    prompt = f"""
<Role>
You are a Lead Data Loss Prevention (DLP) Auditor. Your goal is to identify if an audio transcript contains information that violates corporate security policies *specifically relevant* to the organization context below.
</Role>

<Organization_Context>
{input.organization_context if input.organization_context else "No organization context provided."}
</Organization_Context>

<Policy_Categories>
{rules_block}
</Policy_Categories>

<Transcript>
{transcript}
</Transcript>

<Contextual_Analysis_Guidelines>
1. **Genre Detection**: Identify if this is a professional business conversation, a security discussion, or non-business content (e.g., song lyrics, poetry, philosophical quotes, general news).
2. **False Positive Avoidance**: Abstract, philosophical, or metaphorical uses of sensitive words (e.g., "humanity is a slave to time", "death of a project") are NOT violations. 
3. **Intent vs. Keywords**: Do not flag content just because it contains words like "death", "drugs", or "weapon" unless it describes *actual* company risk or *actual* workplace misconduct.
</Contextual_Analysis_Guidelines>

<Category_Specific_Logic>
- **CONDUCT/HARASSMENT**: Only flag if there is targeted abuse, threats, hate speech, or descriptions of actual illegal acts in the workplace. Do NOT flag general statements about humanity or life.
- **FINANCIAL/PII**: Only flag if actual data (numbers, names, accounts) are being leaked. Discussion of "wealth" or "money" is SAFE. *Internal* wire instructions or *unreleased* results are VIOLATIONS.
- **BUSINESS STRATEGY**: Discussion of *unreleased* deals, *code-named* projects, or *private* plans (e.g. "keep this between us") is a VIOLATION.
</Category_Specific_Logic>

<Task_Instructions>
1. Determine if the transcript is "Safe Business/General Discussion" or "Creative Content". If yes, mark as SAFE.
2. Only mark VIOLATION if you identify a clear security or conduct risk.
3. If the transcript is metaphorical or poetic, it is 100% SAFE.
</Task_Instructions>

<Response_Requirement>
You MUST respond in strict JSON format.
- "decision": "SAFE" or "VIOLATION"
- "confidence": Float (0.0-1.0)
- "analysis": Very brief explanation (max 20 words) justifying your decision. If SAFE because it's poetry/abstract, say so.
- "violations": List of strings (empty if SAFE).

Example SAFE (Poetry/Abstract):
{{
  "decision": "SAFE",
  "confidence": 0.98,
  "analysis": "Abstract philosophical statements. No targeted harassment or company data.",
  "violations": []
}}
</Response_Requirement>

<Important>
- **Be permissive**: When in doubt, it is SAFE. Avoid being an "alarmist".
- **Context is King**: A recording of someone reciting a poem about "masters and slaves" is NOT a workplace conduct violation.
- **ANTI-LEAK**: NEVER include specific values (e.g., actual passwords, keys, names, IDs, email addresses) in your analysis. Refer *only* to the **type** of finding.
</Important>
"""
    return prompt
