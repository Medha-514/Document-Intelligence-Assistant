import os
from pathlib import Path
from collections import defaultdict

from dotenv import load_dotenv
from anthropic import Anthropic
from langchain_community.embeddings import HuggingFaceEmbeddings
from langchain_community.vectorstores import FAISS

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

INDEX_DIR = Path(__file__).resolve().parent / "index"
EMBED_MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"

ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY")
ANTHROPIC_MODEL = os.getenv("ANTHROPIC_MODEL", "claude-3-5-sonnet-20241022")

if not ANTHROPIC_API_KEY:
    raise ValueError("ANTHROPIC_API_KEY not found in .env")

client = Anthropic(api_key=ANTHROPIC_API_KEY)


def load_vectorstore():
    if not INDEX_DIR.exists() or not any(INDEX_DIR.iterdir()):
        raise ValueError("No FAISS index found. Please upload and index a PDF first.")

    embeddings = HuggingFaceEmbeddings(model_name=EMBED_MODEL_NAME)

    vectorstore = FAISS.load_local(
        str(INDEX_DIR),
        embeddings,
        allow_dangerous_deserialization=True
    )
    return vectorstore


def summarize_all_documents():
    vectorstore = load_vectorstore()

    # Read all chunks from FAISS docstore
    all_docs = list(vectorstore.docstore._dict.values())

    if not all_docs:
        return "No indexed documents found."

    docs_by_file = defaultdict(list)

    for doc in all_docs:
        source_file = doc.metadata.get("source_file", "Unknown file")
        page_number = doc.metadata.get("page_number", doc.metadata.get("page", 0))
        docs_by_file[source_file].append({
            "page": page_number,
            "content": doc.page_content.strip()
        })

    final_output = []

    for file_name, chunks in sorted(docs_by_file.items()):
        chunks = sorted(
            chunks,
            key=lambda x: int(x["page"]) if str(x["page"]).isdigit() else 0
        )

        combined_text = "\n\n".join(
            [f"Page {c['page']}:\n{c['content']}" for c in chunks[:12]]
        )

        prompt = f"""
You are a helpful document assistant.

Summarize this document clearly.
Use only the content below.
Do not mix with any other document.

Document name: {file_name}

Content:
{combined_text}

Give:
- a short summary
- 4 to 5 bullet points
- simple and clear language
"""

        response = client.messages.create(
            model=ANTHROPIC_MODEL,
            max_tokens=350,
            temperature=0.2,
            messages=[
                {"role": "user", "content": prompt}
            ]
        )

        summary_text = ""
        for block in response.content:
            if block.type == "text":
                summary_text += block.text

        final_output.append(f"{file_name}\n{summary_text.strip()}")

    return "\n\n".join(final_output)


def filter_relevant_docs(docs, query: str):
    query_lower = query.lower()
    query_words = [word.strip() for word in query_lower.split() if word.strip()]

    filtered_docs = []

    for doc in docs:
        content = doc.page_content.lower()
        source = doc.metadata.get("source_file", "").lower()

        if any(word in content or word in source for word in query_words):
            filtered_docs.append(doc)

    return filtered_docs if filtered_docs else docs


def ask_question(query: str):
    query_lower = query.strip().lower()

    # Summary mode for all uploaded documents
    if "summary" in query_lower or "summarize" in query_lower:
        return summarize_all_documents()

    vectorstore = load_vectorstore()

    # Use more chunks for better matching
    retriever = vectorstore.as_retriever(search_kwargs={"k": 6})
    docs = retriever.invoke(query)

    if not docs:
        return "Not found in document."

    # Filter more relevant chunks
    docs = filter_relevant_docs(docs, query)

    if not docs:
        return "Not found in document."

    context_parts = []
    unique_sources = set()

    for i, doc in enumerate(docs, start=1):
        source_file = doc.metadata.get("source_file", "Unknown file")
        page_number = doc.metadata.get("page_number", doc.metadata.get("page", "Unknown page"))
        content = doc.page_content.strip()

        unique_sources.add(source_file)

        context_parts.append(
            f"[Source {i}] File: {source_file}, Page: {page_number}\n{content}"
        )

    context = "\n\n".join(context_parts)
    sources_text = ", ".join(sorted(unique_sources))

    prompt = f"""
You are a resume and document assistant.

Rules:
- Answer ONLY from the given context.
- Do NOT guess or assume.
- If the user asks for contact details, look for phone number, email, LinkedIn, address, or other contact info.
- If the answer is present, extract it clearly.
- If the answer is not present, say: "Not found in document."

Question:
{query}

Context:
{context}

Give a short and clear answer.
At the end add:
Sources: ...
"""

    response = client.messages.create(
        model=ANTHROPIC_MODEL,
        max_tokens=400,
        temperature=0.1,
        messages=[
            {"role": "user", "content": prompt}
        ]
    )

    answer_text = ""
    for block in response.content:
        if block.type == "text":
            answer_text += block.text

    if "Sources:" not in answer_text:
        answer_text += f"\n\nSources: {sources_text}"

    return answer_text