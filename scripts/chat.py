"""Chat with ScholarPath in the terminal.

    uv run python scripts/chat.py

Type a message and press Enter. Type `quit` to leave. If an email waits for your approval you will be asked what to do,
even after restarting the program.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from scholarpath.app import make_assistant

THREAD = "terminal"


def decide(payload: dict) -> dict | str:
    print("\n--- An email is waiting for your approval ---")
    print(f"To:      {payload['to']}   ({payload['programme']})")
    print(f"Subject: {payload['subject']}\n\n{payload['body']}\n")
    print("Facts used:", "; ".join(payload["facts_used"]) or "none")
    while True:
        choice = input("approve / edit / reject > ").strip().lower()
        if choice in ("approve", "reject"):
            return choice
        if choice == "edit":
            print("Type the new text. Finish with an empty line.")
            lines = []
            while (line := input()) != "":
                lines.append(line)
            return {"decision": "edit", "body": "\n".join(lines)}


def main() -> None:
    assistant = make_assistant()
    print("ScholarPath. Ask about MSc programmes, costs, rules, or ask me to draft an email. Type 'quit' to leave.\n")
    waiting = assistant.pending(THREAD)
    turn = assistant.resume(decide(waiting), THREAD) if waiting else None
    if turn:
        print("\nScholarPath:", turn.reply, "\n")
    while True:
        text = input("you > ").strip()
        if text.lower() in ("quit", "exit"):
            break
        if not text:
            continue
        turn = assistant.ask(text, THREAD)
        while turn.interrupt:
            turn = assistant.resume(decide(turn.interrupt), THREAD)
        print("\nScholarPath:", turn.reply, "\n")


if __name__ == "__main__":
    main()
