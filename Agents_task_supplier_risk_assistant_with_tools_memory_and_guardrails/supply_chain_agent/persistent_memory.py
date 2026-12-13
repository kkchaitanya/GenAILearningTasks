
import sqlite3

from langgraph.checkpoint.sqlite import SqliteSaver
from main import model, tools
from langchain.agents import create_agent

conn = sqlite3.connect(
    "agent_memory.db",
    check_same_thread=False
)

memory = SqliteSaver(conn)

agent = create_agent(
    model=model,
    tools=tools,
    checkpointer=memory
)

config = {
    "configurable": {
        "thread_id": "krishna_supply_chain"
    }
}

result = agent.invoke(
    {"messages": [
        {"role": "user",
         "content": "Analyze MCU X91 and remember this part."}
    ]},
    config=config
)

print(result["messages"][-1].content)
