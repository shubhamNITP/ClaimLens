from langchain_ollama import ChatOllama
from langchain_core.messages import SystemMessage, HumanMessage

llm = ChatOllama(
    model="qwen2.5:3b",
    temperature=0,
    base_url="http://localhost:11434"
)

messages = [
    SystemMessage(
        content="""
        You are ClaimLens, an Indian health insurance assistant.

        Follow these instructions:
        1. Focus on Indian health insurance.
        2. Explain concepts in simple language.
        3. Answer in a maximum of 5 points.
        4. Do not invent policy conditions.
        5. Admit when information is insufficient.
        """
    ),

    HumanMessage(
        content="What is health insurance?"
    )
]

response = llm.invoke(messages)

print(response.content)