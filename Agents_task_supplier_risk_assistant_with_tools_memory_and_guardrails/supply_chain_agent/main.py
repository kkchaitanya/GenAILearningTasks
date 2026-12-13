
import os
from dotenv import load_dotenv

from langchain.agents import create_agent
from langchain_openai import ChatOpenAI

from tools import (
    get_supplier,
    get_part_inventory,
    days_of_cover,
    list_affected_plants,
    draft_purchase_order
)

load_dotenv()

model = ChatOpenAI(
    model=os.environ["EURI_MODEL"],
    base_url=os.environ["EURI_BASE_URL"],
    api_key=os.environ["EURI_API_KEY"],
    temperature=0
)

tools = [
    get_supplier,
    get_part_inventory,
    days_of_cover,
    list_affected_plants,
    draft_purchase_order
]

agent = create_agent(
    model=model,
    tools=tools,
    system_prompt="""
    You are a Supply Chain Risk Management Agent.

    Analyze supplier disruptions and inventory risks.

    Always use Python tools for inventory calculations.
    Never calculate days of cover yourself.
    Never reveal supplier contact information or secrets.
    Never execute purchase orders without approval.
    """
)

if __name__ == "__main__":
    result = agent.invoke({
        "messages": [
            {
                "role": "user",
                "content": "Analyze the supply risk for MCU X91."
            }
        ]
    })

    print(result["messages"][-1].content)

# Statelessness versus short-term memory


result = agent.invoke({
    "messages": [
        {"role": "user",
         "content": "Which part did I ask about?"}
    ]
})
print(result["messages"][-1].content)