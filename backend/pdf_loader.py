
from pathlib import Path
from langchain_community.document_loaders import PyMuPDFLoader
from langchain_text_splitters import RecursiveCharacterTextSplitter


def load_and_split_pdf(pdf_path):

    loader = PyMuPDFLoader(str(pdf_path), mode="page")

    documents = loader.load()

    splitter = RecursiveCharacterTextSplitter(
        chunk_size=500,
        chunk_overlap=100
    )

    chunks = splitter.split_documents(documents)

    return chunks


if __name__ == "__main__":

    pdf_path = (
        Path(__file__).resolve().parent.parent
        / "data"
        / "policy.pdf"
    )

    chunks = load_and_split_pdf(pdf_path)

    print("Total chunks:", len(chunks))

    print(chunks[0].page_content)
