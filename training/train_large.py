"""Train MiniDoorLM from scratch on shards made by prepare_data.py.

    python training/train_large.py --data data/shards/run1 --out runs/run1 --size small

Reads tokens straight from the shard files on disk (memory-mapped), so the
dataset can be far larger than RAM. Built for one consumer GPU:

  - bf16 mixed precision on CUDA (RTX 30xx and newer), fp32 on CPU
  - gradient accumulation for a large effective batch on 12 GB of memory
  - warmup + cosine learning-rate schedule, gradient clipping
  - checkpoints every --save-every steps; --resume continues exactly where
    a crash, reboot or Ctrl+C left off (model, optimizer, step, RNG)
  - held-out validation loss and a short sample at each evaluation
  - progress logged to <out>/log.csv

Checkpoints: <out>/latest.pt (resume from this) and <out>/best.pt (lowest
validation loss: use this one).
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import os
import random
import signal
import sys
import time
from pathlib import Path
from typing import List, Optional

import numpy as np
import torch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from large_model import PRESETS, MiniDoorGPT, ModelConfig  # noqa: E402


class ShardDataset:
    """Random training windows drawn from memory-mapped token shards."""

    def __init__(self, data_dir: Path, split: str, block_size: int):
        meta = json.loads((data_dir / "meta.json").read_text(encoding="utf-8"))
        self.block_size = block_size
        self.arrays: List[np.memmap] = []
        for name in meta["files"][split]:
            array = np.memmap(data_dir / name, dtype=np.uint16, mode="r")
            if len(array) > block_size + 1:
                self.arrays.append(array)
        if not self.arrays:
            raise SystemExit(f"No {split} shard is longer than the block size ({block_size}). "
                             "Use a smaller --block-size or more data.")
        lengths = np.array([len(a) - block_size - 1 for a in self.arrays], dtype=np.float64)
        self.weights = lengths / lengths.sum()
        self.tokens = int(sum(len(a) for a in self.arrays))

    def batch(self, batch_size: int, device: str):
        xs, ys = [], []
        for shard in np.random.choice(len(self.arrays), size=batch_size, p=self.weights):
            array = self.arrays[shard]
            start = np.random.randint(0, len(array) - self.block_size - 1)
            window = torch.from_numpy(array[start:start + self.block_size + 1].astype(np.int64))
            xs.append(window[:-1])
            ys.append(window[1:])
        x, y = torch.stack(xs), torch.stack(ys)
        if device.startswith("cuda"):
            return x.pin_memory().to(device, non_blocking=True), y.pin_memory().to(device, non_blocking=True)
        return x.to(device), y.to(device)


def pick_device(requested: str) -> str:
    if requested != "auto":
        return requested
    if torch.cuda.is_available():
        return "cuda"
    if getattr(torch.backends, "mps", None) and torch.backends.mps.is_available():
        return "mps"
    return "cpu"


def learning_rate(step: int, args) -> float:
    if step < args.warmup_steps:
        return args.lr * (step + 1) / args.warmup_steps
    progress = min(1.0, (step - args.warmup_steps) / max(1, args.max_steps - args.warmup_steps))
    return args.min_lr + 0.5 * (args.lr - args.min_lr) * (1 + math.cos(math.pi * progress))


def save_checkpoint(path: Path, model, optimizer, step: int, best_val: float, config: ModelConfig, args) -> None:
    payload = {
        "model": model.state_dict(),
        "optimizer": optimizer.state_dict(),
        "step": step,
        "best_val_loss": best_val,
        "model_config": config.to_dict(),
        "data_dir": str(args.data),
        "train_args": {k: str(v) if isinstance(v, Path) else v for k, v in vars(args).items()},
        "rng": {
            "python": random.getstate(),
            "numpy": np.random.get_state(),
            "torch": torch.get_rng_state(),
            "cuda": torch.cuda.get_rng_state_all() if torch.cuda.is_available() else None,
        },
    }
    temporary = path.with_suffix(".tmp")
    torch.save(payload, temporary)
    os.replace(temporary, path)  # a crash mid-save never corrupts the last good checkpoint


@torch.no_grad()
def evaluate(model, data: ShardDataset, args, device: str, autocast) -> float:
    model.eval()
    losses = []
    for _ in range(args.eval_iters):
        x, y = data.batch(args.batch_size, device)
        with autocast():
            _, loss = model(x, y)
        losses.append(loss.item())
    model.train()
    return float(np.mean(losses))


@torch.no_grad()
def sample(model, tokenizer, prompt: str, device: str, autocast, stop_token: int) -> str:
    model.eval()
    ids = tokenizer.encode(prompt).ids or [stop_token]
    idx = torch.tensor([ids], dtype=torch.long, device=device)
    with autocast():
        out = model.generate(idx, max_new_tokens=80, stop_token=stop_token)
    model.train()
    return tokenizer.decode(out[0].tolist())


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--data", type=Path, required=True, help="Folder made by prepare_data.py.")
    parser.add_argument("--out", type=Path, required=True, help="Folder for checkpoints and logs.")
    parser.add_argument("--size", choices=sorted(PRESETS), default="small", help="Model size preset.")
    parser.add_argument("--n-layer", type=int)
    parser.add_argument("--n-head", type=int)
    parser.add_argument("--n-embd", type=int)
    parser.add_argument("--block-size", type=int)
    parser.add_argument("--dropout", type=float, default=0.0)
    parser.add_argument("--batch-size", type=int, default=16, help="Sequences per micro-batch.")
    parser.add_argument("--grad-accum", type=int, default=8, help="Micro-batches per optimizer step.")
    parser.add_argument("--max-steps", type=int, default=20000)
    parser.add_argument("--lr", type=float, default=6e-4)
    parser.add_argument("--min-lr", type=float, default=6e-5)
    parser.add_argument("--warmup-steps", type=int, default=500)
    parser.add_argument("--weight-decay", type=float, default=0.1)
    parser.add_argument("--grad-clip", type=float, default=1.0)
    parser.add_argument("--eval-every", type=int, default=500)
    parser.add_argument("--eval-iters", type=int, default=50)
    parser.add_argument("--save-every", type=int, default=500)
    parser.add_argument("--sample-prompt", default="User: Teach me photosynthesis.\nOpenDoor:\n")
    parser.add_argument("--device", default="auto", help="auto, cuda, mps or cpu.")
    parser.add_argument("--compile", action="store_true", help="torch.compile the model (faster on Linux GPUs).")
    parser.add_argument("--resume", action="store_true", help="Continue from <out>/latest.pt.")
    parser.add_argument("--seed", type=int, default=1337)
    parser.add_argument("--max-passes", type=float, default=50,
                        help="Refuse runs that would pass over the training data more times than this.")
    args = parser.parse_args(argv)

    from tokenizers import Tokenizer

    meta = json.loads((args.data / "meta.json").read_text(encoding="utf-8"))
    tokenizer = Tokenizer.from_file(str(args.data / meta["tokenizer"]))
    stop_token = int(meta["end_of_text_id"])

    args.out.mkdir(parents=True, exist_ok=True)
    latest, best = args.out / "latest.pt", args.out / "best.pt"
    checkpoint = None
    if args.resume:
        if not latest.exists():
            raise SystemExit(f"--resume: no checkpoint at {latest}.")
        checkpoint = torch.load(latest, map_location="cpu", weights_only=False)
        config = ModelConfig(**checkpoint["model_config"])
        print(f"Resuming from step {checkpoint['step']:,}.")
    else:
        if latest.exists():
            raise SystemExit(f"{latest} exists. Pass --resume to continue it, or use a new --out folder.")
        preset = dict(PRESETS[args.size])
        for key in ("n_layer", "n_head", "n_embd", "block_size"):
            if getattr(args, key) is not None:
                preset[key] = getattr(args, key)
        config = ModelConfig(vocab_size=meta["vocab_size"], dropout=args.dropout, **preset)

    random.seed(args.seed)
    np.random.seed(args.seed)
    torch.manual_seed(args.seed)

    device = pick_device(args.device)
    device_type = "cuda" if device.startswith("cuda") else device
    use_bf16 = device_type == "cuda" and torch.cuda.is_bf16_supported()
    if device_type == "cuda":
        torch.backends.cuda.matmul.allow_tf32 = True
        torch.backends.cudnn.allow_tf32 = True

    def autocast():
        if use_bf16:
            return torch.autocast(device_type="cuda", dtype=torch.bfloat16)
        return torch.autocast(device_type="cpu", enabled=False)

    train_data = ShardDataset(args.data, "train", config.block_size)
    val_data = ShardDataset(args.data, "val", config.block_size)

    model = MiniDoorGPT(config).to(device)
    optimizer = model.configure_optimizer(args.lr, args.weight_decay, device_type)
    step, best_val = 0, float("inf")

    if checkpoint:
        model.load_state_dict(checkpoint["model"])
        optimizer.load_state_dict(checkpoint["optimizer"])
        step, best_val = checkpoint["step"], checkpoint["best_val_loss"]
        rng = checkpoint["rng"]
        random.setstate(rng["python"])
        np.random.set_state(rng["numpy"])
        torch.set_rng_state(rng["torch"])
        if rng.get("cuda") and torch.cuda.is_available():
            torch.cuda.set_rng_state_all(rng["cuda"])
        del checkpoint

    train_model = torch.compile(model) if args.compile else model

    tokens_per_step = args.batch_size * args.grad_accum * config.block_size
    print(
        f"Device {device}{' (bf16)' if use_bf16 else ''} | {model.num_parameters() / 1e6:.1f}M parameters | "
        f"{train_data.tokens:,} train tokens | {tokens_per_step:,} tokens per step | "
        f"~{tokens_per_step * args.max_steps / max(train_data.tokens, 1):.1f} passes over the data"
    )

    # Far too little data for the run: the model would just memorize it.
    passes = tokens_per_step * args.max_steps / max(train_data.tokens, 1)
    if passes > args.max_passes:
        suggested = max(1, int(3 * train_data.tokens / tokens_per_step))
        raise SystemExit(
            f"\nStopped before training: this run would go over the data ~{passes:,.0f} times, so the model "
            f"would memorize it instead of learning.\n"
            f"  - Add much more licensed text to your sources and prepare the data again (aim for 1-3 passes), or\n"
            f"  - for a quick test on this data, use --max-steps {suggested} (about 3 passes).\n"
            f"  - To run it anyway, raise --max-passes."
        )

    stop_requested = False

    def request_stop(signum, frame):
        nonlocal stop_requested
        stop_requested = True
        print("\nStopping after this step; saving a checkpoint so you can --resume.")

    signal.signal(signal.SIGINT, request_stop)

    log_path = args.out / "log.csv"
    new_log = not log_path.exists() or not args.resume
    log_file = log_path.open("w" if new_log else "a", newline="", encoding="utf-8")
    log = csv.writer(log_file)
    if new_log:
        log.writerow(["step", "train_loss", "val_loss", "lr", "tokens_per_sec", "elapsed_sec"])

    started = time.time()
    window_start, window_tokens = time.time(), 0
    model.train()

    while step < args.max_steps and not stop_requested:
        lr = learning_rate(step, args)
        for group in optimizer.param_groups:
            group["lr"] = lr

        total_loss = 0.0
        for _ in range(args.grad_accum):
            x, y = train_data.batch(args.batch_size, device)
            with autocast():
                _, loss = train_model(x, y)
            (loss / args.grad_accum).backward()
            total_loss += loss.item() / args.grad_accum

        torch.nn.utils.clip_grad_norm_(model.parameters(), args.grad_clip)
        optimizer.step()
        optimizer.zero_grad(set_to_none=True)
        step += 1
        window_tokens += tokens_per_step

        val_loss = ""
        last_step = step == args.max_steps or stop_requested
        if step % args.eval_every == 0 or last_step:
            val_loss = evaluate(model, val_data, args, device, autocast)
            improved = val_loss < best_val
            if improved:
                best_val = val_loss
            rate = window_tokens / max(time.time() - window_start, 1e-6)
            print(f"step {step:,} | train {total_loss:.3f} | val {val_loss:.3f}{' (best)' if improved else ''} | "
                  f"lr {lr:.2e} | {rate:,.0f} tok/s")
            print("  sample:", sample(model, tokenizer, args.sample_prompt, device, autocast, stop_token)
                  .replace("\n", " ")[:200])
            if improved:
                save_checkpoint(best, model, optimizer, step, best_val, config, args)
            log.writerow([step, f"{total_loss:.4f}", f"{val_loss:.4f}", f"{lr:.3e}", f"{rate:.0f}",
                          f"{time.time() - started:.0f}"])
            log_file.flush()
            window_start, window_tokens = time.time(), 0

        if step % args.save_every == 0 or last_step:
            save_checkpoint(latest, model, optimizer, step, best_val, config, args)

    log_file.close()
    print(f"Finished at step {step:,}. Best validation loss {best_val:.3f}. Checkpoints in {args.out}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
