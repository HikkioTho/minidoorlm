"""Try a checkpoint from train_large.py.

    python training/generate_large.py --run runs/run1 --prompt "User: Teach me fractions.\nOpenDoor:\n"
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import torch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from large_model import MiniDoorGPT, ModelConfig  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--run", type=Path, required=True, help="Output folder of train_large.py.")
    parser.add_argument("--checkpoint", default="best.pt")
    parser.add_argument("--prompt", default="User: Teach me photosynthesis.\nOpenDoor:\n")
    parser.add_argument("--max-new-tokens", type=int, default=200)
    parser.add_argument("--temperature", type=float, default=0.8)
    parser.add_argument("--top-k", type=int, default=50)
    args = parser.parse_args()

    from tokenizers import Tokenizer

    checkpoint = torch.load(args.run / args.checkpoint, map_location="cpu", weights_only=False)
    data_dir = Path(checkpoint["data_dir"])
    meta = json.loads((data_dir / "meta.json").read_text(encoding="utf-8"))
    tokenizer = Tokenizer.from_file(str(data_dir / meta["tokenizer"]))

    device = "cuda" if torch.cuda.is_available() else "cpu"
    model = MiniDoorGPT(ModelConfig(**checkpoint["model_config"])).to(device)
    model.load_state_dict(checkpoint["model"])
    model.eval()

    prompt = args.prompt.encode("utf-8").decode("unicode_escape")
    idx = torch.tensor([tokenizer.encode(prompt).ids], dtype=torch.long, device=device)
    out = model.generate(idx, args.max_new_tokens, args.temperature, args.top_k, stop_token=meta["end_of_text_id"])
    print(tokenizer.decode(out[0].tolist()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
