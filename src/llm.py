"""The one Anthropic client the project talks to.

The mentor (V3) and the study assistant (V4) need identical setup: read the key
from the environment, build a client, send one request, return the text. That
lives here so the key check, the model name and the token logging exist once.
"""

import logging
import os
from typing import Dict, List

import anthropic

logger = logging.getLogger(__name__)

MODEL = "claude-sonnet-4-6"


def complete(
    system: str,
    messages: List[Dict[str, str]],
    max_tokens: int,
) -> str:
    """Send one conversation to Claude and return the reply text.

    `messages` is the alternating user/assistant history ending with a user
    turn; pass a single-turn list for a one-shot prompt.
    """
    api_key = os.getenv("ANTHROPIC_API_KEY")
    if not api_key:
        raise RuntimeError(
            "ANTHROPIC_API_KEY environment variable is not set. "
            "Run: export ANTHROPIC_API_KEY=your_key"
        )

    client = anthropic.Anthropic(api_key=api_key)
    response = client.messages.create(
        model=MODEL,
        max_tokens=max_tokens,
        system=system,
        messages=messages,
    )
    logger.info("Claude responded (%d tokens used).", response.usage.output_tokens)
    return response.content[0].text
