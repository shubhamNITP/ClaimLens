
from threading import Lock

from langchain_core.documents import Document


MODEL_NAME = "cross-encoder/ms-marco-MiniLM-L6-v2"

_model = None
_model_lock = Lock()


def get_reranker():
    """
    Load the cross-encoder only once.
    Keep inference on CPU so Ollama can use the GPU.
    """

    global _model

    if _model is None:

        with _model_lock:

            if _model is None:

                from sentence_transformers import CrossEncoder

                print("Loading cross-encoder model...")

                _model = CrossEncoder(
                    MODEL_NAME,
                    device="cpu",
                    max_length=512
                )

                print("Cross-encoder loaded.")

    return _model


def rerank_documents(
    question,
    documents,
    top_k=3,
    model=None,
    return_scores=False
):
    """
    Rerank retrieved documents using query-passage relevance.

    model is optional and allows unit testing with a fake scorer.
    """

    documents = list(documents)

    if not documents:
        return []

    if not question or not question.strip():
        raise ValueError("Question cannot be empty.")

    if top_k < 1:
        raise ValueError("top_k must be at least 1.")

    scorer = model if model is not None else get_reranker()

    # A cross-encoder receives pairs, not independent embeddings.
    pairs = [
        (question, document.page_content)
        for document in documents
    ]

    scores = scorer.predict(
        pairs,
        batch_size=16,
        show_progress_bar=False
    )

    if len(scores) != len(documents):
        raise ValueError("Number of scores does not match documents.")

    ranked = sorted(
        zip(documents, scores),
        key=lambda item: float(item[1]),
        reverse=True
    )

    ranked = ranked[:top_k]

    if return_scores:
        return [
            (document, float(score))
            for document, score in ranked
        ]

    return [
        document
        for document, score in ranked
    ]
