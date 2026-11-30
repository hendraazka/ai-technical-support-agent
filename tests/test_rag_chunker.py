from langchain_core.documents import Document

from app.rag.chunker import split_documents


def test_split_documents_returns_chunks():
    documents = [
        Document(
            page_content="Troubleshooting connection timeout. " * 100,
            metadata={"source": "test-runbook.md"},
        )
    ]

    chunks = split_documents(documents)

    assert len(chunks) > 1
    assert all(isinstance(chunk, Document) for chunk in chunks)


def test_chunk_metadata_is_preserved():
    documents = [
        Document(
            page_content="Docker troubleshooting information.",
            metadata={"source": "docker-runbook.md"},
        )
    ]

    chunks = split_documents(documents)

    assert chunks
    assert chunks[0].metadata["source"] == "docker-runbook.md"


def test_empty_documents_returns_empty_list():
    assert split_documents([]) == []


def test_chunk_size_respects_configuration():
    documents = [
        Document(
            page_content="A" * 2000,
            metadata={"source": "large-runbook.md"},
        )
    ]

    chunks = split_documents(documents)

    assert all(len(chunk.page_content) <= 800 for chunk in chunks)
