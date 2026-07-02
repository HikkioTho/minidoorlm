from learning_object_store import LearningObjectStore
from learning_search import find_best_quick_answer, find_topic_support


TEST_QUERIES = [
    "what is the first law of thermodynamics",
    "whats the 1st law of therodnynamics",
    "what is ohms law",
    "what is cidr",
    "what is a shutoff valve",
    "how do i start plumbing",
    "how do i conlang",
]


def main() -> int:
    store = LearningObjectStore()
    store.initialize()

    print(f"Learning objects in database: {store.count()}")
    print("")

    for query in TEST_QUERIES:
        print("=" * 72)
        print(f"QUERY: {query}")

        quick = find_best_quick_answer(query)

        if quick:
            print(f"QUICK ANSWER: {quick.topic}")
            print(quick.answer)
            print(f"NEXT: {quick.next_step}")
        else:
            print("QUICK ANSWER: none")

        support = find_topic_support(query, limit=3)

        if support:
            print("")
            print("SUPPORT MATCHES:")

            for result in support:
                item = result.learning_object
                print(f"- {item.id} | {item.object_type} | score={result.score}")

        print("")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())