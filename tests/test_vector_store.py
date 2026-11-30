from types import SimpleNamespace
from langchain_core.documents import Document

from app.rag import vector_store


def test_index_documents_returns_zero_when_empty(monkeypatch):
    def should_not_be_called():
        raise AssertionError("get_collection should not be called")

    monkeypatch.setattr(vector_store, "get_collection", should_not_be_called)

    assert vector_store.index_documents([]) == 0


def test_index_documents_upserts_chunks(monkeypatch):
    captured = {}

    class FakeCollection:
        def upsert(self, **kwargs):
            captured.update(kwargs)

    fake_collection = FakeCollection()

    monkeypatch.setattr(
        vector_store,
        "get_collection",
        lambda: fake_collection,
    )

    monkeypatch.setattr(
        vector_store,
        "embed_documents",
        lambda texts: [[0.1, 0.2] for _ in texts],
    )

    chunks = [
        Document(
            page_content="Check Docker service status.",
            metadata={"source": "docker.md", "page": 1},
        ),
        Document(
            page_content="Check CPU usage.",
            metadata={"source": "linux.md", "page": 2},
        ),
    ]

    result = vector_store.index_documents(chunks)

    assert result == 2
    assert len(captured["ids"]) == 2
    assert captured["documents"] == [
        "Check Docker service status.",
        "Check CPU usage.",
    ]
    assert captured["embeddings"] == [
        [0.1, 0.2],
        [0.1, 0.2],
    ]
    assert captured["metadatas"] == [
        {"source": "docker.md", "page": 1},
        {"source": "linux.md", "page": 2},
    ]


def test_search_documents_returns_empty_when_collection_empty(monkeypatch):
    class FakeCollection:
        def count(self):
            return 0

        def query(self, **kwargs):
            raise AssertionError("query should not be called")

    monkeypatch.setattr(
        vector_store,
        "get_collection",
        lambda: FakeCollection(),
    )

    monkeypatch.setattr(
        vector_store,
        "embed_query",
        lambda query: (_ for _ in ()).throw(
            AssertionError("embed_query should not be called")
        ),
    )

    assert vector_store.search_documents("Docker error") == []


def test_search_documents_returns_formatted_results(monkeypatch):
    captured = {}

    class FakeCollection:
        def count(self):
            return 2

        def query(self, **kwargs):
            captured.update(kwargs)
            return {
                "documents": [
                    [
                        "Check Docker service.",
                        "Check container logs.",
                    ]
                ],
                "metadatas": [
                    [
                        {"source": "docker.md"},
                        {"source": "container.md"},
                    ]
                ],
                "distances": [[0.1, 0.2]],
            }

    monkeypatch.setattr(
        vector_store,
        "get_collection",
        lambda: FakeCollection(),
    )

    monkeypatch.setattr(
        vector_store,
        "embed_query",
        lambda query: [0.5, 0.6],
    )

    results = vector_store.search_documents(
        "Docker connection error",
        limit=5,
    )

    assert len(results) == 2
    assert results[0]["content"] == "Check Docker service."
    assert results[0]["metadata"] == {"source": "docker.md"}
    assert results[0]["distance"] == 0.1
    assert results[1]["content"] == "Check container logs."
    assert results[1]["distance"] == 0.2

    assert captured["query_embeddings"] == [[0.5, 0.6]]
    assert captured["n_results"] == 2
    assert captured["include"] == [
        "documents",
        "metadatas",
        "distances",
    ]
