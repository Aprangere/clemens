"""
Generate text with a free, open-weight language model.

Two backends:
- local: the model runs on this machine (downloaded from Hugging Face once);
- api: an OpenAI-compatible server, by default Groq's free plan.

LLM_BACKEND chooses between them. With the default, "auto":
- the local model is used when there is a GPU;
- the API takes over when there is no GPU, or when the local model fails;
- without an API key, only the local model is used.
"""

import logging
import re
import threading
import time
from functools import lru_cache
from urllib.parse import urlparse

import requests

from config import (
    LLM_4BIT,
    LLM_API_BASE,
    LLM_API_KEY,
    LLM_API_MODEL,
    LLM_BACKEND,
    LLM_MAX_TOKENS,
    LLM_MODEL,
)

logger = logging.getLogger(__name__)

# One generation at a time: simultaneous users would exhaust the GPU memory.
_lock = threading.Lock()

# Set when the local model cannot be loaded, to avoid retrying at every question.
_local_unavailable = False


def _has_gpu() -> bool:
    import torch

    return torch.cuda.is_available()


def _api_is_backup() -> bool:
    return LLM_BACKEND == "auto" and bool(LLM_API_KEY)


def uses_api() -> bool:
    """True when the next answer will be requested from the API."""
    if LLM_BACKEND == "api":
        return True
    return _api_is_backup() and (_local_unavailable or not _has_gpu())


def can_switch() -> bool:
    """True when the user can choose: automatic mode, a working GPU and an API key."""
    return _api_is_backup() and _has_gpu() and not _local_unavailable


def describe_local() -> str:
    return LLM_MODEL.split("/")[-1]


def describe_api() -> str:
    return f"{LLM_API_MODEL.split('/')[-1]} via {urlparse(LLM_API_BASE).hostname}"


def describe() -> str:
    return describe_api() if uses_api() else LLM_MODEL.split("/")[-1]


@lru_cache(maxsize=1)
def _load_local():
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig

    kwargs = {"dtype": "auto"}
    if torch.cuda.is_available():
        kwargs = {"dtype": torch.float16, "device_map": {"": 0}}
        if LLM_4BIT:  # about a quarter of the memory, for GPUs around 8 GB
            kwargs["quantization_config"] = BitsAndBytesConfig(
                load_in_4bit=True,
                bnb_4bit_quant_type="nf4",
                bnb_4bit_compute_dtype=torch.float16,
            )
    tokenizer = AutoTokenizer.from_pretrained(LLM_MODEL)
    model = AutoModelForCausalLM.from_pretrained(LLM_MODEL, **kwargs).eval()
    return tokenizer, model


def load() -> None:
    """Load the local model ahead of the first question."""
    global _local_unavailable
    if uses_api():
        return
    try:
        _load_local()
    except Exception:
        if not _api_is_backup():
            raise
        logger.exception("Local model unavailable, switching to the API")
        _local_unavailable = True


def _generate_api(messages: list[dict], max_tokens: int) -> str:
    headers = {"Authorization": f"Bearer {LLM_API_KEY}"} if LLM_API_KEY else {}
    body = {
        "model": LLM_API_MODEL,
        "messages": messages,
        "max_tokens": max_tokens,
        "temperature": 0.0,
    }
    # Some models reason before answering: it uses up the quota, and can leave no answer at all.
    host = urlparse(LLM_API_BASE).hostname
    if host == "api.groq.com" and LLM_API_MODEL.startswith("qwen/"):
        body["reasoning_effort"] = "none"
    elif host == "openrouter.ai":
        body["reasoning"] = {"effort": "none"}

    for attempt in range(3):
        response = requests.post(
            f"{LLM_API_BASE.rstrip('/')}/chat/completions",
            headers=headers,
            json=body,
            timeout=180,
        )
        if response.status_code not in (429, 503) or attempt == 2:
            break
        try:
            wait = float(response.headers.get("retry-after", ""))
        except ValueError:
            wait = 2.0**attempt
        if wait > 30:  # daily quota reached: waiting would not help
            break
        time.sleep(wait)
    response.raise_for_status()
    choice = response.json()["choices"][0]
    text = choice["message"].get("content") or ""
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL).strip()
    if not text:
        raise RuntimeError(f"Empty answer from the API (finish_reason: {choice.get('finish_reason')})")
    return text


def _generate_local(messages: list[dict], max_tokens: int) -> str:
    import torch

    tokenizer, model = _load_local()
    text = tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
    with _lock, torch.inference_mode():
        inputs = tokenizer(text, add_special_tokens=False, return_tensors="pt").to(model.device)
        output = model.generate(
            **inputs,
            max_new_tokens=max_tokens,
            do_sample=False,  # same question, same answer
            temperature=None,
            top_p=None,
            top_k=None,
            repetition_penalty=1.05,
            pad_token_id=tokenizer.eos_token_id,
        )
    new_tokens = output[0, inputs.input_ids.shape[1] :]
    return tokenizer.decode(new_tokens, skip_special_tokens=True).strip()


def generate_with_origin(
    messages: list[dict], max_tokens: int = LLM_MAX_TOKENS, backend: str | None = None
) -> tuple[str, bool]:
    """
    Return the text, and whether it came from the API.

    backend: "local" or "api" for the user's own choice, None for the configured behaviour.
    With "local", nothing is ever sent to the API, even if the local model fails.
    """
    if backend == "local":
        return _generate_local(messages, max_tokens), False
    if backend != "api" and not uses_api():
        try:
            return _generate_local(messages, max_tokens), False
        except Exception:
            if not _api_is_backup():
                raise
            logger.exception("Local generation failed, using the API for this request")
    return _generate_api(messages, max_tokens), True


def generate(messages: list[dict], max_tokens: int = LLM_MAX_TOKENS) -> str:
    return generate_with_origin(messages, max_tokens)[0]
