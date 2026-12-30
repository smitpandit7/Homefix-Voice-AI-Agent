"""Helper script to generate one successful and one failed LangSmith trace."""

from src.runner import run_langsmith_demo_traces
import json

if __name__ == "__main__":
    print(json.dumps(run_langsmith_demo_traces(), indent=2))
