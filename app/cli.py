"""Quick verification of the same graph without a browser."""
import argparse

from app.config import Settings
from app.runtime import ResearchRuntime


def main():
    parser = argparse.ArgumentParser(description="Run a research turn.")
    parser.add_argument("question")
    parser.add_argument("--thread-id", default="cli-demo")
    args = parser.parse_args()
    with ResearchRuntime(Settings.from_env()) as runtime:
        result = runtime.turn(args.thread_id, args.question)
    print(result["answer"])
    if result["sources"]:
        print("\nSources")
        for number, source in enumerate(result["sources"], 1):
            print(f"{number}. {source['title']} ({source['url'] or source['reference']})")
    for warning in result["warnings"]:
        print(f"\n{warning}")
    return int(bool(result["error"]))


if __name__ == "__main__":
    raise SystemExit(main())
