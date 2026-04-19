from pathlib import Path
from langchain_community.document_loaders import PyPDFLoader
from langchain_community.embeddings import HuggingFaceEmbeddings
from langchain_community.vectorstores import FAISS
from langchain_text_splitters import RecursiveCharacterTextSplitter

BASE_DIR = Path(__file__).resolve().parent
PDFS_DIR = BASE_DIR / "pdfs"
INDEX_DIR = BASE_DIR / "index"

PDFS_DIR.mkdir(parents=True, exist_ok=True)
INDEX_DIR.mkdir(parents=True, exist_ok=True)

EMBED_MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"


def load_all_pdfs():
    pdf_files = sorted(PDFS_DIR.glob("*.pdf"))

    if not pdf_files:
        raise ValueError(f"No PDFs found in {PDFS_DIR}")

    all_docs = []

    for pdf_file in pdf_files:
        loader = PyPDFLoader(str(pdf_file))
        docs = loader.load()

        for doc in docs:
            doc.metadata["source_file"] = pdf_file.name
            doc.metadata["page_number"] = doc.metadata.get("page", 0) + 1

        all_docs.extend(docs)

    return all_docs, pdf_files


def build_full_index():
    all_docs, pdf_files = load_all_pdfs()

    splitter = RecursiveCharacterTextSplitter(
        chunk_size=400,
        chunk_overlap=80
    )
    split_docs = splitter.split_documents(all_docs)

    embeddings = HuggingFaceEmbeddings(model_name=EMBED_MODEL_NAME)

    vectorstore = FAISS.from_documents(split_docs, embeddings)
    vectorstore.save_local(str(INDEX_DIR))

    return {
        "message": "Full index built successfully",
        "total_pdfs": len(pdf_files),
        "pdf_files": [pdf.name for pdf in pdf_files],
        "total_chunks": len(split_docs),
        "index_path": str(INDEX_DIR)
    }


def build_or_update_index(uploaded_pdf_path: str):
    uploaded_pdf = Path(uploaded_pdf_path)

    if not uploaded_pdf.exists():
        raise FileNotFoundError(f"Uploaded PDF not found: {uploaded_pdf_path}")

    destination = PDFS_DIR / uploaded_pdf.name

    if uploaded_pdf.resolve() != destination.resolve():
        destination.write_bytes(uploaded_pdf.read_bytes())

    return build_full_index()


if __name__ == "__main__":
    result = build_full_index()
    print(result)