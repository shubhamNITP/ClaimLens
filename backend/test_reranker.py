
import unittest

from langchain_core.documents import Document

from reranker import rerank_documents


class FakeCrossEncoder:

    def predict(self, pairs, **kwargs):

        scores = []

        for question, passage in pairs:

            if "room rent limit" in passage.lower():
                scores.append(9.0)

            elif "copayment" in passage.lower():
                scores.append(5.0)

            else:
                scores.append(-2.0)

        return scores


class RerankerTests(unittest.TestCase):

    def setUp(self):

        self.documents = [
            Document(page_content="Company introduction."),
            Document(page_content="A copayment of 10 percent applies."),
            Document(page_content="Room rent limit is INR 5000 per day."),
        ]

        self.model = FakeCrossEncoder()

    def test_relevant_document_moves_to_first(self):

        results = rerank_documents(
            "What is the room rent limit?",
            self.documents,
            top_k=3,
            model=self.model
        )

        self.assertIn(
            "room rent limit",
            results[0].page_content.lower()
        )

    def test_top_k_is_respected(self):

        results = rerank_documents(
            "What is the room rent limit?",
            self.documents,
            top_k=2,
            model=self.model
        )

        self.assertEqual(len(results), 2)

    def test_empty_documents(self):

        results = rerank_documents(
            "What is the room rent limit?",
            [],
            model=self.model
        )

        self.assertEqual(results, [])

    def test_scores_are_returned(self):

        results = rerank_documents(
            "What is the room rent limit?",
            self.documents,
            top_k=3,
            model=self.model,
            return_scores=True
        )

        self.assertEqual(len(results), 3)

        self.assertGreaterEqual(
            results[0][1],
            results[1][1]
        )


if __name__ == "__main__":

    unittest.main()
