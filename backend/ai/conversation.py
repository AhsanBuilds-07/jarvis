"""In-memory turns. Each WebSocket owns one Conversation."""
from collections import deque
from dataclasses import dataclass


def tokens(text: str) -> int:
    # Approximation without a second model/tokenizer. Allow extra space for
    # punctuation, code, non-Latin text and Ollama chat template delimiters.
    return 12 + (len(text.encode("utf-8")) + 1) // 2


@dataclass(frozen=True)
class Turn:
    question: str
    answer: str
    count: int


class Conversation:
    def __init__(self):
        self.turns: deque[Turn] = deque(maxlen=10)

    def prepare(self, system: str, question: str, context: int, limit: int, retry: bool, examples=(), opening=""):
        budget = context - tokens(system) - tokens(question) - 96
        budget -= sum(tokens(item["content"]) for item in examples)
        if opening:
            budget -= tokens(opening)
        if budget < 128:
            raise ValueError("Please shorten the question or increase the context window.")
        # Keep room for a recent follow-up even on the 2048 setting.
        output = min(limit, max(128, budget // 2))
        remaining = budget - output
        history = list(self.turns)
        if retry:
            history.pop()
        pairs = []
        for turn in reversed(history):
            if turn.count > remaining:
                break
            remaining -= turn.count
            pairs.append(turn)
        messages = [{"role": "system", "content": system}]
        for turn in reversed(pairs):
            messages.extend([{"role": "user", "content": turn.question},
                             {"role": "assistant", "content": turn.answer}])
        messages.extend(examples)
        messages.append({"role": "user", "content": question})
        if opening:
            messages.append({"role": "assistant", "content": opening})
        return messages, output

    def remember(self, question: str, answer: str, generated: int, retry: bool):
        if retry:
            self.turns.pop()
        self.turns.append(Turn(question, answer, tokens(question) + (generated + 12 if generated else tokens(answer))))
