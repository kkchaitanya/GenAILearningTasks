
from langchain.agents import create_agent
from langchain.agents.middleware import HumanInTheLoopMiddleware
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from main import model
from tools import (
    get_part_inventory,
    days_of_cover,
    draft_purchase_order
)

approval_memory = InMemorySaver()

agent = create_agent(
    model=model,
    tools=[
        get_part_inventory,
        days_of_cover,
        draft_purchase_order
    ],
    middleware=[
        HumanInTheLoopMiddleware(
            interrupt_on={
                "draft_purchase_order": {
                    "allowed_decisions": ["approve", "reject"]
                }
            }
        )
    ],
    checkpointer=approval_memory
)

config = {
    "configurable": {
        "thread_id": "purchase_order_001"
    }
}

# Step 1: Agent proposes an order.
result = agent.invoke(
    {"messages": [
        {
            "role": "user",
            "content": """
            Draft a purchase order for 20,000 MCU X91 units
            from alternate supplier SUP002.
            """
        }
    ]},
    config=config
)

# Step 2: Inspect the pending approval.
print(result)

# Step 3: Human approves or rejects.
decision = input(
    "Approve purchase order? (yes/no): "
).strip().lower()

if decision == "yes":
    final_result = agent.invoke(
        Command(resume={
            "decisions": [{"type": "approve"}]
        }),
        config=config
    )
else:
    final_result = agent.invoke(
        Command(resume={
            "decisions": [
                {
                    "type": "reject",
                    "message": "Purchase order rejected by reviewer."
                }
            ]
        }),
        config=config
    )

print(final_result)
