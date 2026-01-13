import base64
import json

image_path = "/private/var/folders/39/n44d7_5958x60c5swhpwg50r0000gn/T/gradio/403f69b2b9bb8a0aa63b3997b0e455186a83f1ae33c0d74fb65d2fcf6f9ec139/creditcard11_1673843633892.png"
with open(image_path, "rb") as f:
    image_data = base64.b64encode(f.read()).decode("utf-8")

schema = {
    "title": "Answer",
    "type": "object",
    "properties": {
        "answer": {
            "enum": ["yes", "no"],
            "description": "Does the image contains blocked information or not? Enum: [yes, no]"
        },
        "confidence": {
            "type": "number",
            "description": "Percentage number on how confidence you are with the answer. From 0.0 to 1.0. Example: 0.3 (30%)"
        },
        "analysis": {
            "type": "string",
            "description": "Explanation on why the answer was yes or no. No more than 100 words.",
            "maxLength": 1000
        }
    },
    "required": ["answer", "confidence", "analysis"]
}

prompt = (
    "You are a security juror in a DLP (Data Loss Prevention) system. "
    "Analyze this image and its context for sensitive or blocked information. "
    "Context - Detected labels: person, cashier paying for credit card payment. "
    "Context - Image Caption: N/A. "
    "Does the image contain blocked information such as identity cards, passports, "
    "credit cards, driver's licenses, or source code? "
    "Be decisive and follow the schema perfectly. Output in JSON format."
)

payload = {
    "source": "qwen3-vl:2b",
    "messages": [
        {
            "role": "user",
            "content": prompt,
            "images": [image_data]
        }
    ],
    "format": schema,
    "stream": False
}

with open("payload_chat.json", "w") as f:
    json.dump(payload, f)

print("Payload saved to payload_chat.json")
print("\nRun this curl command to test (Chat API):")
print("curl http://localhost:11434/api/chat -d @payload_chat.json")
