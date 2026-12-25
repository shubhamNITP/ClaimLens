
import re

from rank_bm25 import BM25Okapi
from langchain_core.documents import Document
from rag import vector_store, chain, format_docs

from reranker import rerank_documents

# Step 1: Load existing indexed chunks
data = vector_store.get(
    include=["documents", "metadatas"]
)

chunks = [
    Document(page_content=text, metadata=metadata)
    for text, metadata in zip(
        data["documents"],
        data["metadatas"]
    )
    if text and text.strip()
]

if not chunks:
    raise ValueError("No indexed chunks. Run vector_store.py first.")


# Step 2: Tokenization
def tokenize(text):
    return re.findall(r"\w+", text.lower())


tokenized_corpus = [
    tokenize(doc.page_content)
    for doc in chunks
]


# Step 3: Initialize BM25
bm25 = BM25Okapi(tokenized_corpus)


# Step 4: Sparse retrieval
def sparse_search(question, k=5):

    query_tokens = tokenize(question)

    scores = bm25.get_scores(query_tokens)

    ranked_indices = sorted(
        range(len(scores)),
        key=lambda i: scores[i],
        reverse=True
    )

    matching_indices = [
        i for i in ranked_indices
        if set(query_tokens).intersection(tokenized_corpus[i])
    ]

    return [
        chunks[i]
        for i in matching_indices[:k]
    ]


# Step 5: Dense retrieval
def dense_search(question, k=5):

    return vector_store.similarity_search(
        question,
        k=k
    )


# Step 6: Identify identical chunks
def document_key(doc):

    return (
        doc.metadata.get("source"),
        doc.metadata.get("page"),
        doc.page_content
    )


# Step 7: Reciprocal Rank Fusion
def reciprocal_rank_fusion(results, k=60):

    scores = {}
    documents = {}

    for ranked_list in results:

        seen = set()

        for rank, doc in enumerate(ranked_list, start=1):

            key = document_key(doc)

            if key in seen:
                continue

            seen.add(key)

            documents[key] = doc

            scores[key] = scores.get(key, 0) + 1 / (k + rank)

    ranked_keys = sorted(
        scores,
        key=scores.get,
        reverse=True
    )

    return [
        documents[key]
        for key in ranked_keys
    ]


# Step 8: Hybrid retrieval

def hybrid_search(question, top_k=3):

    # Step 1: Retrieve candidates from both search systems
    dense_results = dense_search(question, k=10)

    sparse_results = sparse_search(question, k=10)

    # Step 2: Combine rankings
    fused_results = reciprocal_rank_fusion([
        dense_results,
        sparse_results
    ])

    # Step 3: Keep the top 10 unique candidates
    candidates = fused_results[:10]

    # Step 4: Rerank using the cross-encoder
    final_results = rerank_documents(
        question,
        candidates,
        top_k=top_k
    )

    return final_results


# Step 9: Generate answer
def ask_question(question):

    documents = hybrid_search(question)

    if not documents:
        return "Insufficient information.", []

    context = format_docs(documents)

    answer = chain.invoke({
        "context": context,
        "question": question
    })

    return answer, documents


# Step 10: Interactive testing
if __name__ == "__main__":

    print("ClaimLens Hybrid RAG")
    print("Indexed chunks:", len(chunks))

    while True:

        question = input("\nAsk ClaimLens: ").strip()

        if question.lower() == "exit":
            break

        if not question:
            continue

        answer, documents = ask_question(question)

        print("\nClaimLens:", answer)

        print("\nRetrieved Sources:")

        for i, doc in enumerate(documents):

            print(f"\nSource {i + 1}")
            print("Page:", doc.metadata["page"] + 1)
            print(doc.page_content)
            print("-" * 50)
