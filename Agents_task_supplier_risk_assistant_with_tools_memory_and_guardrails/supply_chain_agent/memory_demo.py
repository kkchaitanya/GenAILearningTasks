
from langgraph.checkpoint.memory import InMemorySaver
from langchain.agents import create_agent
from main import model, tools

memory = InMemorySaver()

agent = create_agent(
    model=model,
    tools=tools,
    checkpointer=memory
)

user1 = {
    "configurable": {"thread_id": "user_001"}
}

user2 = {
    "configurable": {"thread_id": "user_002"}
}

# User 1
agent.invoke(
    {"messages": [
        {"role": "user", "content": "Analyze MCU X91."}
    ]},
    config=user1
)

# User 2
agent.invoke(
    {"messages": [
        {"role": "user", "content": "Analyze Nanocore."}
    ]},
    config=user2
)

# User 1 follow-up
result1 = agent.invoke(
    {"messages": [
        {"role": "user",
         "content": "Which part did I ask about?"}
    ]},
    config=user1
)

# User 2 follow-up
result2 = agent.invoke(
    {"messages": [
        {"role": "user",
         "content": "Which part did I ask about?"}
    ]},
    config=user2
)

print("User 1:", result1["messages"][-1].content)
print("User 2:", result2["messages"][-1].content)

# Inspect stored conversation
print(agent.get_state(user1))
print(agent.get_state(user2))
