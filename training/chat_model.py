"""Chat with a trained OpenDoor model in the terminal.

    python training/chat_model.py --model runs/qwen-v2/merged
    python training/chat_model.py --model Qwen/Qwen3-4B-Instruct-2507 --adapter runs/qwen-v2/adapter

Type a question and press Enter. The model answers in the OpenDoor lesson
format, and a line underneath shows whether the answer passes the format
checks. Type quit (or press Ctrl+D) to stop.

Each question is answered on its own, the way the model was trained, so it
doesn't remember earlier questions.

The app's safety checks run first, exactly as on the website: messages
that suggest someone is struggling get the care card, blocked requests get
the app's decline message, sex-ed questions get the
health-class card, and gun-care questions get the safety card. Those never
reach the model.

Nothing is saved unless you pass --save FILE. Your test questions are never
added to training data.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

TRAINING_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(TRAINING_DIR))
sys.path.insert(0, str(TRAINING_DIR.parent))
from lesson_schema import validate  # noqa: E402

DIM, GREEN, YELLOW, RED, BOLD, RESET = "\033[2m", "\033[32m", "\033[33m", "\033[31m", "\033[1m", "\033[0m"


def color(text: str, code: str) -> str:
    return f"{code}{text}{RESET}" if sys.stdout.isatty() else text


def safety_reply(question: str):
    """(label, text) when the app would answer without the model, else None."""
    import sex_ed
    from learning_guard import check_text_safety, firearm_care_card
    from wellbeing import care_card

    care = care_card(question)
    if care:
        title, body = care
        return "OpenDoor care card", f"{title}\n\n{body}"
    decision = check_text_safety(question)
    if not decision.allowed:
        return "Declined by OpenDoor's safety check", decision.user_message or decision.reason
    if sex_ed.classify(question) == "sex_ed":
        title, body = sex_ed.answer(question)
        return "OpenDoor health-class card", f"{title}\n\n{body}"
    card = firearm_care_card(question)
    if card:
        title, body = card
        return "OpenDoor safety card", f"{title}\n\n{body}"
    return None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--model", required=True, help="Merged model folder, or the base model when using --adapter.")
    parser.add_argument("--adapter", help="LoRA adapter folder (e.g. runs/qwen-v2/adapter).")
    parser.add_argument("--load-in-4bit", action="store_true", help="Use less GPU memory.")
    parser.add_argument("--max-new-tokens", type=int, default=500)
    parser.add_argument("--temperature", type=float, default=0.0,
                        help="0 = the same answer every time (default). Try 0.7 for more variety.")
    parser.add_argument("--save", type=Path, help="Append each question and answer to this file (JSON lines).")
    args = parser.parse_args()

    import torch
    import model_io
    from transformers import TextStreamer

    print(f"Loading {args.model}{' + ' + args.adapter if args.adapter else ''}...")
    model, tokenizer, device = model_io.load(args.model, args.adapter, args.load_in_4bit)
    print(color("Ready. Ask OpenDoor something (quit to stop).", GREEN))

    while True:
        try:
            question = input(color("\nYou: ", BOLD)).strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not question:
            continue
        if question.lower() in {"quit", "exit", "q"}:
            break

        handled = safety_reply(question)
        if handled:
            label, reply = handled
            print(color(f"[{label}; the model wasn't used]", YELLOW))
            print(reply)
            source = label
        else:
            print(color("OpenDoor:", BOLD))
            prompt = model_io.render_prompt(tokenizer, [{"role": "user", "content": question}])
            inputs = tokenizer(prompt, return_tensors="pt", add_special_tokens=False).to(device)
            sampling = args.temperature > 0
            with torch.no_grad():
                output = model.generate(
                    **inputs,
                    max_new_tokens=args.max_new_tokens,
                    do_sample=sampling,
                    temperature=args.temperature if sampling else None,
                    top_p=0.9 if sampling else None,
                    top_k=None,
                    pad_token_id=tokenizer.pad_token_id,
                    streamer=TextStreamer(tokenizer, skip_prompt=True, skip_special_tokens=True),
                )
            reply = tokenizer.decode(output[0, inputs["input_ids"].shape[1]:], skip_special_tokens=True).strip()
            report = validate(question, reply)
            if report.ok:
                print(color(f"[format OK {report.score}/100, {report.kind}]", DIM))
            for error in report.errors:
                print(color(f"[format problem: {error}]", RED))
            for warning in report.warnings:
                print(color(f"[note: {warning}]", DIM))
            source = "model"

        if args.save:
            args.save.parent.mkdir(parents=True, exist_ok=True)
            with args.save.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps({"at": datetime.now(timezone.utc).isoformat(), "question": question,
                                         "answer": reply, "source": source}, ensure_ascii=False) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
