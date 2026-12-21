
from pathlib import Path
from hashlib import sha256
from langchain_chroma import Chroma
from langchain_ollama import OllamaEmbeddings
from pdf_loader import load_and_split_pdf

BASE_DIR = Path(__file__).resolve().parent.parent

PDF_PATH = BASE_DIR / "data" / "synthetic_policy.pdf"

DB_PATH = BASE_DIR / "chroma_db"

# Step 1: Load and split PDF
chunks = load_and_split_pdf(PDF_PATH)

# Step 2: Initialize embedding model
embeddings = OllamaEmbeddings(
    model="nomic-embed-text",
    base_url="http://127.0.0.1:11434"
)

# Step 3: Generate a document-specific identifier
document_id = sha256(PDF_PATH.read_bytes()).hexdigest()[:16]

# Step 4: Store chunks and embeddings
vector_store = Chroma.from_documents(
    documents=chunks,
    embedding=embeddings,
    collection_name=f"claimlens_{document_id}",
    persist_directory=str(DB_PATH),
    ids=[
        f"{document_id}_{i}"
        for i in range(len(chunks))
    ]
)

print("Chunks indexed:", len(chunks))

# Step 5: Retrieve relevant documents
query = input("Enter your question: ")

results = vector_store.similarity_search(
    query,
    k=3
)

# Step 6: Display retrieved documents
for i, doc in enumerate(results):

    print(f"\nResult {i + 1}")
    print("Page:", doc.metadata["page"] + 1)
    print(doc.page_content)
    print("-" * 50)
