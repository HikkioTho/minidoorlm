"""The large-scale training pipeline, end to end on a tiny sample:

  prepare_data  -> refuses unlicensed sources and learner data; writes
                   shards that decode back to the original text
  train_large   -> trains, checkpoints, and resumes from the checkpoint
  export + finetune_open_model -> LoRA on a tiny local stand-in model,
                   training only on the tutor's replies

Skips cleanly when the training libraries (requirements-train.txt) aren't
installed, since the web app doesn't need them.
"""

import importlib.util
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
TRAINING = REPO_ROOT / "training"
PY = sys.executable


def have(*modules):
    return all(importlib.util.find_spec(name) for name in modules)


def run(*args, expect_ok=True):
    result = subprocess.run([PY, *map(str, args)], capture_output=True, text=True, cwd=REPO_ROOT)
    if expect_ok and result.returncode != 0:
        raise AssertionError(f"{args[0]} failed:\n{result.stdout[-2000:]}\n{result.stderr[-2000:]}")
    return result


def write_manifest(folder: Path, sources):
    path = folder / "manifest.json"
    path.write_text(json.dumps({"sources": sources}), encoding="utf-8")
    return path


def test_prepare_and_train(work: Path):
    teaching = REPO_ROOT / "data" / "training" / "opendoor_teaching_examples_v4.txt"

    no_license = write_manifest(work, [{"name": "x", "path": str(teaching), "license": ""}])
    result = run(TRAINING / "prepare_data.py", "--manifest", no_license, "--out", work / "a", expect_ok=False)
    assert result.returncode != 0 and "no license" in (result.stdout + result.stderr)
    (REPO_ROOT / "runtime").mkdir(exist_ok=True)
    learner = write_manifest(work, [{"name": "x", "path": str(REPO_ROOT / "runtime"), "license": "mine"}])
    result = run(TRAINING / "prepare_data.py", "--manifest", learner, "--out", work / "b", expect_ok=False)
    assert result.returncode != 0 and "learner data" in (result.stdout + result.stderr)

    manifest = write_manifest(work, [
        {"name": "teaching", "path": str(teaching), "license": "OpenDoor project content (owned)",
         "format": "text", "split_on": "### EXAMPLE START"},
        # The same file again: every document is a duplicate and must be dropped.
        {"name": "teaching again", "path": str(teaching), "license": "OpenDoor project content (owned)",
         "format": "text", "split_on": "### EXAMPLE START"},
    ])
    shards = work / "shards"
    run(TRAINING / "prepare_data.py", "--manifest", manifest, "--out", shards, "--vocab-size", "1500")
    meta = json.loads((shards / "meta.json").read_text())
    assert meta["documents"]["duplicates_removed"] == meta["documents"]["kept"]
    assert meta["train_tokens"] > 5000 and meta["val_tokens"] > 0

    import numpy as np
    from tokenizers import Tokenizer

    tokenizer = Tokenizer.from_file(str(shards / "tokenizer.json"))
    decoded = tokenizer.decode(np.fromfile(shards / "train_00000.bin", dtype=np.uint16)[:40].tolist())
    assert decoded.startswith("User: Teach me"), decoded

    # The default run length on this tiny dataset would just memorize it.
    memorize = run(TRAINING / "train_large.py", "--data", shards, "--out", work / "too_long", "--size", "tiny",
                   "--block-size", "64", expect_ok=False)
    assert memorize.returncode != 0 and "memorize" in (memorize.stdout + memorize.stderr)
    assert not (work / "too_long" / "latest.pt").exists()

    common = ["--data", shards, "--out", work / "run", "--block-size", "64", "--batch-size", "4", "--grad-accum", "1",
              "--warmup-steps", "2", "--eval-every", "5", "--eval-iters", "2", "--save-every", "5"]
    run(TRAINING / "train_large.py", *common, "--size", "tiny", "--max-steps", "10")
    assert (work / "run" / "latest.pt").exists() and (work / "run" / "best.pt").exists()
    refused = run(TRAINING / "train_large.py", *common, "--size", "tiny", "--max-steps", "10", expect_ok=False)
    assert refused.returncode != 0, "Must not silently overwrite an existing run."
    resumed = run(TRAINING / "train_large.py", *common, "--resume", "--max-steps", "15")
    assert "Resuming from step 10" in resumed.stdout and "Finished at step 15" in resumed.stdout

    import torch

    assert torch.load(work / "run" / "latest.pt", map_location="cpu", weights_only=False)["step"] == 15
    out = run(TRAINING / "generate_large.py", "--run", work / "run", "--max-new-tokens", "10")
    assert out.stdout.strip()
    print("test_prepare_and_train ... passed")
    return shards


def test_finetune(work: Path, shards: Path):
    jsonl = work / "teaching.jsonl"
    run(TRAINING / "export_teaching_jsonl.py", "--out", jsonl)
    assert len(jsonl.read_text().splitlines()) > 50

    from transformers import LlamaConfig, LlamaForCausalLM, PreTrainedTokenizerFast

    base = work / "tiny_base"
    tokenizer = PreTrainedTokenizerFast(tokenizer_file=str(shards / "tokenizer.json"),
                                        eos_token="<|endoftext|>", bos_token="<|endoftext|>")
    tokenizer.chat_template = ("{% for m in messages %}<|{{ m['role'] }}|>\n{{ m['content'] }}"
                               "{% if m['role'] == 'assistant' %}<|endoftext|>{% endif %}\n{% endfor %}")
    LlamaForCausalLM(LlamaConfig(
        vocab_size=tokenizer.vocab_size, hidden_size=32, intermediate_size=64, num_hidden_layers=1,
        num_attention_heads=2, num_key_value_heads=2, max_position_embeddings=256,
    )).save_pretrained(base)
    tokenizer.save_pretrained(base)

    sys.path.insert(0, str(TRAINING))
    from finetune_open_model import IGNORE, encode_conversation

    messages = [{"role": "user", "content": "Teach me fractions."}, {"role": "assistant", "content": "A fraction is a part."}]
    encoded = encode_conversation(tokenizer, messages, 256)
    trained = tokenizer.decode([i for i, label in zip(encoded["input_ids"], encoded["labels"]) if label != IGNORE])
    assert "fraction is a part" in trained and "Teach me" not in trained, "Only the tutor's reply is trained on."

    run(TRAINING / "finetune_open_model.py", "--base-model", base, "--data", jsonl, "--out", work / "ft",
        "--epochs", "1", "--batch-size", "16", "--max-length", "128", "--merge")
    assert (work / "ft" / "adapter" / "adapter_model.safetensors").exists()
    assert (work / "ft" / "merged").exists()
    print("test_finetune ... passed")


def main():
    if not have("torch", "numpy", "tokenizers"):
        print("training pipeline smoke test skipped (pip install -r requirements-train.txt)")
        return

    work = Path(tempfile.mkdtemp(prefix="opendoor_training_test_"))
    try:
        shards = test_prepare_and_train(work)
        if have("transformers", "peft"):
            test_finetune(work, shards)
        else:
            print("test_finetune skipped (transformers/peft not installed)")
        print("\nAll training pipeline smoke tests passed.")
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    main()
