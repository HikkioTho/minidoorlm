"""Load a chat model (a merged model, a base model, or base + LoRA adapter)
and generate replies in batches. Shared by evaluate_model.py and
draft_lessons.py."""

from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Optional, Sequence

import torch


def check_model_location(name: str, what: str = "model") -> None:
    """Fail with a plain message when a local folder is missing, instead of
    the library's confusing "Repo id must be in the form..." error.
    Hugging Face ids look like 'org/name' (one slash); anything else that
    isn't an existing folder must be a mistyped or moved local path."""

    path = Path(name).expanduser()
    if path.exists():
        return
    looks_local = name.startswith((".", "/", "~")) or name.count("/") != 1 or "\\" in name
    if looks_local:
        raise SystemExit(
            f"Can't find the {what} folder '{name}' (looked in {Path.cwd()}).\n"
            "Check the path, or run the command from the folder that contains it.\n"
            "To find it:  find ~ -maxdepth 6 -type d -name merged 2>/dev/null"
        )


def load(model_path: str, adapter: Optional[str] = None, load_in_4bit: bool = False):
    from transformers import AutoModelForCausalLM, AutoTokenizer

    check_model_location(model_path)
    if adapter:
        check_model_location(adapter, "adapter")

    device = "cuda" if torch.cuda.is_available() else "cpu"
    dtype = torch.bfloat16 if device == "cuda" and torch.cuda.is_bf16_supported() else torch.float32

    tokenizer_source = adapter if adapter and (Path(adapter) / "tokenizer_config.json").exists() else model_path
    tokenizer = AutoTokenizer.from_pretrained(tokenizer_source)
    tokenizer.padding_side = "left"  # batched generation continues each prompt from its end
    if tokenizer.pad_token_id is None:
        tokenizer.pad_token = tokenizer.eos_token or tokenizer.unk_token

    kwargs = {"dtype": dtype}
    if load_in_4bit:
        from transformers import BitsAndBytesConfig

        kwargs["quantization_config"] = BitsAndBytesConfig(
            load_in_4bit=True, bnb_4bit_quant_type="nf4", bnb_4bit_compute_dtype=torch.bfloat16
        )
        kwargs["device_map"] = {"": 0}

    model = AutoModelForCausalLM.from_pretrained(model_path, **kwargs)
    if adapter:
        from peft import PeftModel

        model = PeftModel.from_pretrained(model, adapter)
    if not load_in_4bit:
        model.to(device)
    model.eval()
    return model, tokenizer, device


def render_prompt(tokenizer, messages: List[Dict]) -> str:
    if getattr(tokenizer, "chat_template", None):
        return tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
    # Same fallback format finetune_open_model.py trains with.
    parts = []
    for message in messages:
        label = {"user": "### Learner:", "assistant": "### OpenDoor:", "system": "### Instructions:"}.get(message["role"], "")
        parts.append(f"{label}\n{message['content']}\n\n")
    return (tokenizer.bos_token or "") + "".join(parts) + "### OpenDoor:\n"


@torch.no_grad()
def generate(model, tokenizer, device, conversations: Sequence[List[Dict]], max_new_tokens: int = 400,
             temperature: float = 0.0, num_return_sequences: int = 1, batch_size: int = 8,
             seed: Optional[int] = None) -> List[List[str]]:
    """One list of replies per conversation. temperature 0 means greedy
    (repeatable); above 0 samples, which candidates need for variety."""

    if seed is not None:
        torch.manual_seed(seed)

    results: List[List[str]] = []
    for start in range(0, len(conversations), batch_size):
        prompts = [render_prompt(tokenizer, c) for c in conversations[start:start + batch_size]]
        inputs = tokenizer(prompts, return_tensors="pt", padding=True, add_special_tokens=False).to(device)
        sampling = temperature > 0
        output = model.generate(
            **inputs,
            max_new_tokens=max_new_tokens,
            do_sample=sampling,
            temperature=temperature if sampling else None,
            top_p=0.9 if sampling else None,
            top_k=None,
            num_return_sequences=num_return_sequences,
            pad_token_id=tokenizer.pad_token_id,
        )
        prompt_length = inputs["input_ids"].shape[1]
        texts = tokenizer.batch_decode(output[:, prompt_length:], skip_special_tokens=True)
        for index in range(len(prompts)):
            chunk = texts[index * num_return_sequences:(index + 1) * num_return_sequences]
            results.append([text.strip() for text in chunk])
    return results
