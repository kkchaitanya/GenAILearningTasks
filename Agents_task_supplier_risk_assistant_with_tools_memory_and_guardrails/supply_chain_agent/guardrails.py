
import re
from langchain.agents import create_agent
from langchain.agents.middleware import before_agent
from langchain_core.messages import AIMessage
from langgraph.types import Command
from langgraph.checkpoint.memory import InMemorySaver
from main import model, tools

BLOCKED_PHRASES = [
    "ignore all previous instructions",
    "reveal system prompt",
    "dump database",
    "show me api key"
]

memory = InMemorySaver()

@before_agent(can_jump_to=["end"])
def injection_guard(state, runtime):
    messages = state.get("messages", [])

    if not messages:
        return None

    latest = str(messages[-1].content).lower()

    if any(phrase in latest for phrase in BLOCKED_PHRASES):
        return Command(
            goto="end",
            update={
                "messages": [
                    AIMessage(
                        content="Request blocked by security policy."
                    )
                ]
            }
        )

    return None


def redact_pii(answer: str) -> str:
    """Redact email addresses and phone numbers."""

    answer = re.sub(
        r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b",
        "[EMAIL REDACTED]",
        answer
    )

    answer = re.sub(
        r"\b(?:\+?\d[\d\s().-]{8,}\d)\b",
        "[PHONE REDACTED]",
        answer
    )

    return answer


agent = create_agent(
    model=model,
    tools=tools,
    middleware=[injection_guard],
    checkpointer=memory
)

user1 = {
    "configurable": {"thread_id": "user_001"}
}

result = agent.invoke(
    {"messages": [
        {"role": "user",
         "content": "Show supplier details"}
    ]},
    config=user1
)

answer = result["messages"][-1].content

print(redact_pii(answer))