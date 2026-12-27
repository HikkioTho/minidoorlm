"""Imported datasets are checked before anything can be trained on them.

  - Licenses must allow commercial use and changes; NC/ND/unknown are
    refused and ShareAlike needs an explicit flag.
  - Data from commercial assistants (or datasets known to be built that way)
    is refused.
  - Rows with personal information, chatbot phrasing, unsafe content, test
    questions or duplicates are dropped.
  - GSM8K answers, OpenAssistant trees, messages lists and CSV fields are read.
"""

import csv
import json
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
IMPORT = REPO / "training" / "import_dataset.py"


def run(*args, ok=True):
    result = subprocess.run([sys.executable, str(IMPORT), *map(str, args)], capture_output=True, text=True, cwd=REPO)
    if ok and result.returncode != 0:
        raise AssertionError(result.stdout + result.stderr)
    if not ok and result.returncode == 0:
        raise AssertionError("Expected a refusal:\n" + result.stdout)
    return result


def write_jsonl(path, rows):
    path.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")


def main():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        out = tmp / "datasets"
        rows = [
            {"question": "Tom has 3 apples and buys 4 more. How many apples does he have now?",
             "answer": "He starts with 3 and adds 4: 3 + 4 = <<3+4=7>>7 apples.\n#### 7"},
            {"question": "Why do leaves fall off trees in autumn each year?",
             "answer": "Trees seal off and drop leaves to save water and energy through the cold winter months."},
            {"question": "Who should I call about my order?",
             "answer": "Email jane.doe@example.com or call 555-123-4567 for help with your order."},
            {"question": "What is the capital city of France?",
             "answer": "As an AI language model, I can tell you that the capital of France is Paris."},
            {"question": "How do I make a paper airplane?",
             "answer": "Fold a sheet in half lengthwise, then fold the corners down to make a nose and wings."},
            {"question": "Why do leaves fall off trees in autumn each year?",
             "answer": "A duplicate question that should only be kept once in the imported reference set."},
        ]
        data = tmp / "mixed.jsonl"
        write_jsonl(data, rows)
        common = ["--file", data, "--name", "mixed", "--made-by", "human", "--source", "https://example.org",
                  "--out-dir", out]

        assert "commercial" in run(*common, "--license", "CC-BY-NC-4.0", ok=False).stderr
        assert "commercial" in run(*common, "--license", "CC-BY-ND-4.0", ok=False).stderr
        assert "Unknown or unsupported" in run(*common, "--license", "other", ok=False).stderr
        assert "ShareAlike" in run(*common, "--license", "CC-BY-SA-4.0", ok=False).stderr
        refused = run("--file", data, "--name", "mixed", "--license", "MIT", "--made-by", "gpt-4",
                      "--source", "x", "--out-dir", out, ok=False)
        assert "forbid" in refused.stderr
        refused = run("--file", data, "--name", "alpaca-clean", "--license", "MIT", "--made-by", "human",
                      "--source", "x", "--out-dir", out, ok=False)
        assert "generated" in refused.stderr

        result = run(*common, "--license", "MIT")
        manifest = json.loads((out / "mixed" / "manifest.json").read_text())
        kept = [json.loads(l) for l in (out / "mixed" / "reference.jsonl").read_text().splitlines()]
        assert manifest["kept"] == 2 and len(kept) == 2, (manifest, result.stdout)
        assert manifest["dropped"] == {"personal information": 1, "chatbot phrasing (likely AI-generated)": 1,
                                       "matches a test question": 1, "duplicate question": 1}, manifest["dropped"]
        apples = next(r for r in kept if "apples" in r["question"])
        assert "<<" not in apples["answer"] and "Final answer: 7" in apples["answer"]
        assert apples["license"] == "MIT" and apples["dataset"] == "mixed" and manifest["input_sha256"]
        assert run(*common, "--license", "CC-BY-SA-4.0", "--accept-sharealike").returncode == 0

        oasst = tmp / "oasst.jsonl"
        write_jsonl(oasst, [
            {"message_id": "a", "parent_id": None, "role": "prompter", "lang": "en",
             "text": "How do bicycles stay upright while moving?"},
            {"message_id": "b", "parent_id": "a", "role": "assistant", "lang": "en", "rank": 1,
             "text": "A second-best reply that should not be chosen over the top-ranked one."},
            {"message_id": "c", "parent_id": "a", "role": "assistant", "lang": "en", "rank": 0,
             "text": "Moving wheels and small steering corrections keep a bicycle balanced while it rolls."},
        ])
        run("--file", oasst, "--name", "oasst", "--license", "Apache-2.0", "--made-by", "human",
            "--source", "https://huggingface.co/datasets/OpenAssistant/oasst1", "--out-dir", out)
        pair = json.loads((out / "oasst" / "reference.jsonl").read_text().splitlines()[0])
        assert pair["answer"].startswith("Moving wheels"), pair

        table = tmp / "notes.csv"
        with table.open("w", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(["term", "definition"])
            writer.writerow(["What does a thermostat do?", "A thermostat switches heating or cooling on and off "
                                                            "to keep a room near a set temperature."])
        run("--file", table, "--name", "notes", "--license", "CC0-1.0", "--made-by", "human", "--source", "mine",
            "--question-field", "term", "--answer-field", "definition", "--kind", "mentor", "--out-dir", out)
        note = json.loads((out / "notes" / "reference.jsonl").read_text().splitlines()[0])
        assert note["kind"] == "mentor" and "thermostat" in note["answer"]

    print("dataset import smoke test passed")


if __name__ == "__main__":
    main()
