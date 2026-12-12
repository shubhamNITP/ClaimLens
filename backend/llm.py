
from langchain_ollama import ChatOllama
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import StrOutputParser

llm = ChatOllama(
    model="qwen2.5:3b",
    temperature=0,
    base_url="http://127.0.0.1:11434"
)

prompt = ChatPromptTemplate.from_messages([
    (
        "system",
        """
        You are ClaimLens, an Indian health insurance assistant.
        Explain concepts in simple language.
        Do not invent policy conditions.
        Keep your answers concise.
        """
    ),
    (
        "human",
        "{question}"
    )
])

# Output parser
parser = StrOutputParser()

# Create LCEL chain
chain = prompt | llm | parser

question = input("Ask ClaimLens: ")

# Streaming response
print("\nClaimLens: ", end="")

for chunk in chain.stream({"question": question}):
    print(chunk, end="", flush=True)

print()
