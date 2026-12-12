
from langchain_ollama import OllamaEmbeddings

embeddings = OllamaEmbeddings(
    model="nomic-embed-text",
    base_url="http://127.0.0.1:11434"
)

text = "Health insurance covers eligible medical expenses."

vector = embeddings.embed_query(text)

print("Text:", text)
print("Vector dimensions:", len(vector))
print("First 10 values:", vector[:10])
