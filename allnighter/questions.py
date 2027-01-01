"""An agent asks a person something, and goes on working meanwhile.

It says what it assumes until somebody answers. So a question never stops the night, and the person finds it on top of the
page with buttons, and as a notification. The answer reaches the working agent with its next action, and all others as a decision.
"""
import secrets
import time

from allnighter.board import get, list_values, put, read_board

MOST_OPEN = 3  # questions at the same time. More, and nobody reads them
MOST_OPTIONS, LONGEST, LONGEST_OPTION = 4, 240, 60


def list_open(board):
    """What nobody has answered yet, the oldest first, each with its id."""
    return sorted(({**question, "id": key} for key, question in list_values(board, "question").items() if "answer" not in question), key=lambda question: question["time"])


def ask_person(project, text, meanwhile, options=(), agent="", person="", task=""):
    """Returns what to tell the agent."""
    text, meanwhile, options = text.strip(), (meanwhile or "").strip(), [option.strip() for option in options if option.strip()]
    if not text or len(text) > LONGEST:
        raise ValueError(f"Ask one thing, in at most {LONGEST} characters and in words that a tired person understands.")
    if len(meanwhile.split()) < 3:
        raise ValueError('Say with --meanwhile what you go on with until somebody answers, for example: --meanwhile "I build it for schools first". Never wait for the answer.')
    if len(options) > MOST_OPTIONS or any(len(option) > LONGEST_OPTION for option in options):
        raise ValueError(f"Give at most {MOST_OPTIONS} options of at most {LONGEST_OPTION} characters, with | between them.")
    asked = list_values(read_board(project), "question")
    same = next((question for question in asked.values() if question["text"].lower() == text.lower()), None)
    if same:
        return f"That was answered already: {same['answer']}" if "answer" in same else f"That was asked already, and nobody has answered yet. Go on: {same['meanwhile']}"
    if sum("answer" not in question for question in asked.values()) >= MOST_OPEN:
        raise ValueError(f'{MOST_OPEN} questions wait for an answer already. Decide this one yourself, in the way that is easiest to change later, and write it down: allnighter note "..."')
    put(project, f"question/{secrets.token_hex(3)}", {"text": text, "meanwhile": meanwhile, "options": options, "agent": agent, "person": person, "task": task, "time": time.time()})
    return f"The team sees your question now. Don't wait for the answer. Go on: {meanwhile}"


def answer_question(project, question_id, answer, person):
    from allnighter.hackathon import add_note, one_line
    from allnighter.talk import tell

    question, answer = get(project, f"question/{question_id}"), answer.strip()
    if question is None:
        raise ValueError("This question doesn't exist any more.")
    if "answer" in question:
        raise ValueError(f"{question['answered_by']} has answered this already: {question['answer']}")
    if not answer:
        raise ValueError("Choose an answer, or write one.")
    put(project, f"question/{question_id}", {**question, "answer": answer[:1000], "answered_by": person, "answered": time.time()})
    said = one_line(f"{question['text']} {person} answered: {answer}", 480)
    add_note(project, said, by="person")
    tell(project, f"{said} If your work went on with something else meanwhile ({question['meanwhile']}), change it now.")
    return "Your agents know it now."
