import base64
import json
import logging
from functools import lru_cache
from typing import Optional

from openai import AsyncAzureOpenAI

from bot.config import settings

logger = logging.getLogger(__name__)


@lru_cache(maxsize=1)
def _get_client() -> AsyncAzureOpenAI:
    """Return a cached, authenticated AsyncAzureOpenAI client."""
    logger.info("Initializing AsyncAzureOpenAI client...")
    client = AsyncAzureOpenAI(
        api_key=settings.AZURE_OPENAI_API_KEY,
        azure_endpoint=settings.AZURE_OPENAI_ENDPOINT,
        api_version=settings.AZURE_OPENAI_API_VERSION,
    )
    logger.info("AsyncAzureOpenAI client ready")
    return client


async def chat(
    messages: list[dict],
    system_prompt: Optional[str] = None,
    deployment: Optional[str] = None,
    temperature: float = 0.3,
) -> str:
    """
    Send a list of messages to the LLM and return the assistant's reply as text.

    messages format: [{"role": "user", "content": "..."}, {"role": "assistant", "content": "..."}, ...]
    """
    client = _get_client()
    chosen_deployment = deployment or settings.AZURE_OPENAI_DEPLOYMENT

    full_messages = []
    if system_prompt:
        full_messages.append({"role": "system", "content": system_prompt})
    full_messages.extend(messages)

    try:
        response = await client.chat.completions.create(
            model=chosen_deployment,
            messages=full_messages,
            temperature=temperature,
        )
        reply = response.choices[0].message.content
        logger.info(
            f"Chat call OK ({chosen_deployment}, {len(full_messages)} msgs, "
            f"{response.usage.total_tokens} tokens)"
        )
        return reply

    except Exception as e:
        logger.error(f"LLM chat call failed: {e}")
        raise


RECEIPT_EXTRACTION_SYSTEM_PROMPT = """You are an expert at extracting structured data from receipt images.

Extract these fields from the receipt in the image:
- date: the transaction date in ISO 8601 format (YYYY-MM-DD). If year is missing, assume current year. If date is completely absent, use today's date.
- vendor: the name of the merchant/store/restaurant. Use the most prominent business name visible.
- amount: the TOTAL amount charged, as a number (float). Look for "Total", "Grand Total", "Amount Due", or similar. NOT the subtotal.
- currency: the three-letter ISO currency code (USD, EUR, GBP, INR, etc.). Infer from currency symbols, location, or vendor if not explicit.
- category: classify the expense into ONE of these categories: Food, Transport, Lodging, Software, Office, Entertainment, Health, Other.
- notes: any brief context that would be useful to remember (e.g., "business lunch", "team coffee", "taxi to airport"). Keep under 100 chars. Empty string if nothing noteworthy.

Respond ONLY with a valid JSON object with exactly these six keys. No markdown, no code fences, no explanation.

Example response:
{"date": "2026-04-22", "vendor": "Starbucks", "amount": 6.40, "currency": "USD", "category": "Food", "notes": "Morning coffee"}

If the image is unreadable, blurry, or not a receipt, respond with:
{"error": "Could not extract receipt data", "reason": "<brief explanation>"}
"""


async def extract_receipt_data(image_bytes: bytes) -> dict:
    client = _get_client()
    base64_image = base64.b64encode(image_bytes).decode("utf-8")

    raw_output = ""
    try:
        response = await client.chat.completions.create(
            model=settings.AZURE_OPENAI_DEPLOYMENT,
            messages=[
                {"role": "system", "content": RECEIPT_EXTRACTION_SYSTEM_PROMPT},
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": "Extract the receipt data from this image."},
                        {
                            "type": "image_url",
                            "image_url": {
                                "url": f"data:image/jpeg;base64,{base64_image}",
                                "detail": "high",
                            },
                        },
                    ],
                },
            ],
            response_format={"type": "json_object"},
            temperature=0.1,
        )

        raw_output = response.choices[0].message.content
        logger.info(f"Receipt extraction complete ({response.usage.total_tokens} tokens)")

        parsed = json.loads(raw_output)
        return parsed

    except json.JSONDecodeError as e:
        logger.error(f"Failed to parse LLM output as JSON: {e}. Raw output: {raw_output}")
        return {"error": "Invalid JSON from LLM", "reason": str(e)}

    except Exception as e:
        logger.error(f"Receipt extraction failed: {e}")
        return {"error": "Extraction failed", "reason": str(e)}