import sys
from pathlib import Path


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from learning_search import find_best_quick_answer, search_learning_objects
from quick_answer_engine import build_quick_answer


def main() -> None:
    python_answer = find_best_quick_answer("what is a python dictionary")
    assert python_answer is not None
    assert "dictionary" in python_answer.topic.lower()

    api_answer = build_quick_answer("what is fastapi")
    assert api_answer.answer_type == "learning_database"
    assert "FastAPI" in api_answer.title

    results = search_learning_objects("active recall study memory", limit=3)
    assert results
    print("learning seed smoke ok")


if __name__ == "__main__":
    main()
