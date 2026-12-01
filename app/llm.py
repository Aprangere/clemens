"""
Generate text with a free, open-weight language model.

Two ways to run it, chosen in app/.env:
- on this machine (default): the model is downloaded from Hugging Face once;
- on a server: set LLM_API_BASE to any OpenAI-compatible endpoint
  (Ollama, vLLM, a hosted API), for machines without a suitable GPU.
"""

import threading
from functools import lru_cache

import requests

from config import LLM_4BIT, LLM_API_BASE, LLM_API_KEY, LLM_MAX_TOKENS, LLM_MODEL

# One generation at a time: simultaneous users would exhaust the GPU memory.
_lock = threading.Lock()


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
    if not LLM_API_BASE:
        _load_local()


def _generate_remote(messages: list[dict], max_tokens: int) -> str:
    headers = {"Authorization": f"Bearer {LLM_API_KEY}"} if LLM_API_KEY else {}
    response = requests.post(
        f"{LLM_API_BASE.rstrip('/')}/chat/completions",
        headers=headers,
        json={
            "model": LLM_MODEL,
            "messages": messages,
            "max_tokens": max_tokens,
            "temperature": 0.0,
        },
        timeout=180,
    )
    response.raise_for_status()
    return response.json()["choices"][0]["message"]["content"].strip()


def _generate_local(messages: list[dict], max_tokens: int) -> str:
    import torch

    tokenizer, model = _load_local()
    text = tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
    inputs = tokenizer(text, add_special_tokens=False, return_tensors="pt").to(model.device)
    with _lock, torch.inference_mode():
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


def generate(messages: list[dict], max_tokens: int = LLM_MAX_TOKENS) -> str:
    backend = _generate_remote if LLM_API_BASE else _generate_local
    return backend(messages, max_tokens)
