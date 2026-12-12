"""Fine-tune an open model on OpenDoor's teaching style with LoRA.

    python training/finetune_open_model.py \\
        --base-model <hugging-face-id-or-local-folder> \\
        --data data/finetune/opendoor_teaching.jsonl \\
        --out runs/finetune1

The base model already knows a lot; this teaches it how OpenDoor teaches.
LoRA trains small adapter weights instead of the whole model, so a
7-8B-parameter model fits on a 12 GB GPU with --load-in-4bit (QLoRA, needs
`pip install bitsandbytes`), and a 1-3B model fits without it.

Data: JSONL, one conversation per line, either
    {"messages": [{"role": "user", "content": "..."}, {"role": "assistant", "content": "..."}]}
or  {"prompt": "...", "response": "..."}
Only the assistant's replies are trained on; the learner's turns are context.

Check the base model's license before you use or share what you train.

Outputs in --out:
  adapter/        the trained LoRA adapter (small; load on top of the base)
  epoch_N/        adapter after each epoch (resume with --resume-adapter)
  merged/         full model with the adapter merged in (with --merge)
  log.csv         train and validation loss per epoch
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import random
import sys
import time
from pathlib import Path
from typing import Dict, List, Optional

import torch

IGNORE = -100
FALLBACK_TEMPLATE = {"user": "### Learner:\n{content}\n\n", "assistant": "### OpenDoor:\n{content}"}


def load_conversations(path: Path) -> List[List[Dict]]:
    conversations = []
    with path.open(encoding="utf-8") as handle:
        for number, line in enumerate(handle, 1):
            line = line.strip()
            if not line:
                continue
            row = json.loads(line)
            if "messages" in row:
                messages = row["messages"]
            elif "prompt" in row and "response" in row:
                messages = [{"role": "user", "content": row["prompt"]}, {"role": "assistant", "content": row["response"]}]
            else:
                raise SystemExit(f"{path}:{number}: expected 'messages' or 'prompt'/'response'.")
            if not any(m.get("role") == "assistant" for m in messages):
                continue
            conversations.append(messages)
    if not conversations:
        raise SystemExit(f"No conversations with an assistant reply in {path}.")
    return conversations


def encode_conversation(tokenizer, messages: List[Dict], max_length: int) -> Optional[Dict]:
    """Token ids with labels only on assistant replies. Uses the model's own
    chat template when it has one, so the result matches how it's prompted."""

    input_ids: List[int] = []
    labels: List[int] = []
    use_template = bool(getattr(tokenizer, "chat_template", None))

    for index, message in enumerate(messages):
        if use_template:
            before = tokenizer.apply_chat_template(messages[:index], tokenize=False) if index else ""
            after = tokenizer.apply_chat_template(
                messages[: index + 1], tokenize=False,
                add_generation_prompt=False,
            )
            piece = after[len(before):]
        else:
            piece = FALLBACK_TEMPLATE.get(message["role"], "{content}\n\n").format(content=message["content"])
            if index == 0 and tokenizer.bos_token:
                piece = tokenizer.bos_token + piece
            if message["role"] == "assistant" and tokenizer.eos_token:
                piece += tokenizer.eos_token

        ids = tokenizer(piece, add_special_tokens=False)["input_ids"]
        input_ids.extend(ids)
        labels.extend(ids if message["role"] == "assistant" else [IGNORE] * len(ids))

    input_ids, labels = input_ids[:max_length], labels[:max_length]
    if all(label == IGNORE for label in labels):
        return None  # the reply was cut off entirely; nothing to learn from
    return {"input_ids": input_ids, "labels": labels}


def collate(batch: List[Dict], pad_id: int, device: str):
    length = max(len(item["input_ids"]) for item in batch)
    ids = torch.full((len(batch), length), pad_id, dtype=torch.long)
    labels = torch.full((len(batch), length), IGNORE, dtype=torch.long)
    mask = torch.zeros((len(batch), length), dtype=torch.long)
    for row, item in enumerate(batch):
        n = len(item["input_ids"])
        ids[row, :n] = torch.tensor(item["input_ids"])
        labels[row, :n] = torch.tensor(item["labels"])
        mask[row, :n] = 1
    return ids.to(device), labels.to(device), mask.to(device)


@torch.no_grad()
def evaluate(model, examples, args, pad_id, device, autocast) -> float:
    if not examples:
        return float("nan")
    model.eval()
    losses = []
    for start in range(0, len(examples), args.batch_size):
        ids, labels, mask = collate(examples[start:start + args.batch_size], pad_id, device)
        with autocast():
            losses.append(model(input_ids=ids, attention_mask=mask, labels=labels).loss.item())
    model.train()
    return sum(losses) / len(losses)


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--base-model", required=True, help="Hugging Face model id or local folder.")
    parser.add_argument("--data", type=Path, required=True, help="JSONL conversations.")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--epochs", type=int, default=3)
    parser.add_argument("--batch-size", type=int, default=4)
    parser.add_argument("--grad-accum", type=int, default=4)
    parser.add_argument("--lr", type=float, default=2e-4)
    parser.add_argument("--max-length", type=int, default=1024)
    parser.add_argument("--lora-r", type=int, default=16)
    parser.add_argument("--lora-dropout", type=float, default=0.05)
    parser.add_argument("--val-fraction", type=float, default=0.05)
    parser.add_argument("--load-in-4bit", action="store_true", help="QLoRA: 4-bit base model (needs bitsandbytes).")
    parser.add_argument("--gradient-checkpointing", action="store_true", help="Less memory, ~30%% slower.")
    parser.add_argument("--resume-adapter", type=Path, help="Continue training this adapter (an epoch_N folder).")
    parser.add_argument("--merge", action="store_true", help="Also save the full merged model to <out>/merged.")
    parser.add_argument("--seed", type=int, default=1337)
    args = parser.parse_args(argv)

    from peft import LoraConfig, PeftModel, get_peft_model
    from transformers import AutoModelForCausalLM, AutoTokenizer

    random.seed(args.seed)
    torch.manual_seed(args.seed)

    device = "cuda" if torch.cuda.is_available() else "cpu"
    use_bf16 = device == "cuda" and torch.cuda.is_bf16_supported()

    def autocast():
        if use_bf16:
            return torch.autocast(device_type="cuda", dtype=torch.bfloat16)
        return torch.autocast(device_type="cpu", enabled=False)

    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from model_io import check_model_location

    check_model_location(args.base_model, "base model")
    if args.resume_adapter:
        check_model_location(str(args.resume_adapter), "adapter")
    tokenizer = AutoTokenizer.from_pretrained(args.base_model)
    if tokenizer.pad_token_id is None:
        tokenizer.pad_token = tokenizer.eos_token or tokenizer.unk_token

    load_kwargs = {"torch_dtype": torch.bfloat16 if use_bf16 else torch.float32}
    if args.load_in_4bit:
        if device != "cuda":
            raise SystemExit("--load-in-4bit needs an NVIDIA GPU.")
        try:
            from transformers import BitsAndBytesConfig
            import bitsandbytes  # noqa: F401
        except ImportError as error:
            raise SystemExit("--load-in-4bit needs bitsandbytes: pip install bitsandbytes") from error
        load_kwargs["quantization_config"] = BitsAndBytesConfig(
            load_in_4bit=True, bnb_4bit_quant_type="nf4", bnb_4bit_compute_dtype=torch.bfloat16,
            bnb_4bit_use_double_quant=True,
        )
        load_kwargs["device_map"] = {"": 0}

    model = AutoModelForCausalLM.from_pretrained(args.base_model, **load_kwargs)
    if args.load_in_4bit:
        from peft import prepare_model_for_kbit_training

        model = prepare_model_for_kbit_training(model, use_gradient_checkpointing=args.gradient_checkpointing)
    elif args.gradient_checkpointing:
        model.gradient_checkpointing_enable()
        model.enable_input_require_grads()
    if not args.load_in_4bit:
        model.to(device)

    if args.resume_adapter:
        model = PeftModel.from_pretrained(model, str(args.resume_adapter), is_trainable=True)
        print(f"Resuming adapter from {args.resume_adapter}.")
    else:
        model = get_peft_model(model, LoraConfig(
            r=args.lora_r, lora_alpha=2 * args.lora_r, lora_dropout=args.lora_dropout,
            target_modules="all-linear", task_type="CAUSAL_LM",
        ))
    trainable = sum(p.numel() for p in model.parameters() if p.requires_grad)
    total = sum(p.numel() for p in model.parameters())
    print(f"Device {device}{' (bf16)' if use_bf16 else ''} | training {trainable / 1e6:.2f}M of {total / 1e6:.1f}M parameters")

    conversations = load_conversations(args.data)
    random.shuffle(conversations)
    encoded = [e for e in (encode_conversation(tokenizer, c, args.max_length) for c in conversations) if e]
    val_count = max(1, int(len(encoded) * args.val_fraction)) if len(encoded) > 10 else 0
    val_examples, train_examples = encoded[:val_count], encoded[val_count:]
    print(f"{len(train_examples)} training / {len(val_examples)} validation conversations")

    optimizer = torch.optim.AdamW((p for p in model.parameters() if p.requires_grad), lr=args.lr, weight_decay=0.0)
    steps_per_epoch = math.ceil(len(train_examples) / (args.batch_size * args.grad_accum))
    total_steps = max(1, steps_per_epoch * args.epochs)
    warmup = max(1, total_steps // 20)
    scheduler = torch.optim.lr_scheduler.LambdaLR(
        optimizer,
        lambda step: min(1.0, (step + 1) / warmup) * 0.5 * (1 + math.cos(math.pi * min(1.0, step / total_steps))),
    )

    args.out.mkdir(parents=True, exist_ok=True)
    with (args.out / "log.csv").open("w", newline="", encoding="utf-8") as log_file:
        log = csv.writer(log_file)
        log.writerow(["epoch", "train_loss", "val_loss", "elapsed_sec"])
        started = time.time()
        model.train()

        for epoch in range(1, args.epochs + 1):
            random.shuffle(train_examples)
            batches = [train_examples[i:i + args.batch_size] for i in range(0, len(train_examples), args.batch_size)]
            epoch_losses = []

            for index, batch in enumerate(batches, 1):
                ids, labels, mask = collate(batch, tokenizer.pad_token_id, device)
                with autocast():
                    loss = model(input_ids=ids, attention_mask=mask, labels=labels).loss
                (loss / args.grad_accum).backward()
                epoch_losses.append(loss.item())

                if index % args.grad_accum == 0 or index == len(batches):
                    torch.nn.utils.clip_grad_norm_((p for p in model.parameters() if p.requires_grad), 1.0)
                    optimizer.step()
                    scheduler.step()
                    optimizer.zero_grad(set_to_none=True)

            train_loss = sum(epoch_losses) / len(epoch_losses)
            val_loss = evaluate(model, val_examples, args, tokenizer.pad_token_id, device, autocast)
            print(f"epoch {epoch} | train {train_loss:.3f} | val {val_loss:.3f}")
            log.writerow([epoch, f"{train_loss:.4f}", f"{val_loss:.4f}", f"{time.time() - started:.0f}"])
            log_file.flush()
            model.save_pretrained(str(args.out / f"epoch_{epoch}"))

    model.save_pretrained(str(args.out / "adapter"))
    tokenizer.save_pretrained(str(args.out / "adapter"))
    print(f"Saved adapter to {args.out / 'adapter'}")

    if args.merge:
        if args.load_in_4bit:
            print("Skipping --merge: merge into a full-precision copy of the base model instead (see docs).")
        else:
            merged = model.merge_and_unload()
            merged.save_pretrained(str(args.out / "merged"))
            tokenizer.save_pretrained(str(args.out / "merged"))
            print(f"Saved merged model to {args.out / 'merged'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
