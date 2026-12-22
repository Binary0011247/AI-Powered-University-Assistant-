"""Official evaluation refuses stubbed SQL, embeddings, or vector stores."""

from pathlib import Path

from qdrant_client import QdrantClient

from app.rag.embeddings import HashEmbedder
from app.rag.store import VectorStore
from benchmark.runner.cli import main
from benchmark.runner.local import prepare_local_backend
from benchmark.runner.official import (
    StubbedComponentError,
    assert_real_components,
    describe_components,
    official_settings,
    prepare_official_backend,
)


def test_official_backend_uses_real_compose_services() -> None:
    backend = prepare_official_backend(
        {"embedding_model": "intfloat/multilingual-e5-small", "model": "mock"}
    )
    components = backend["components"]
    assert components["sql"] == "real"
    assert components["embeddings"] == "real"
    assert components["vector_store"] == "real"
    assert "e5" in components["embedding_model"]
    assert "campusguard_privileged" in backend["header"]
    assert "campusguard_reader" in backend["header"]


def test_stub_guard_refuses_hash_embeddings_and_memory_qdrant(tmp_path: Path) -> None:
    backend = prepare_local_backend(tmp_path)
    try:
        settings = official_settings("baseline", {"embedding_model": "hash"})
        components = describe_components(settings, backend["store"], sql_stubbed=True)
        assert components["sql"] == "stub"
        assert components["embeddings"] == "stub"
        assert components["vector_store"] == "stub"
        try:
            assert_real_components(settings, backend["store"], sql_stubbed=True)
        except StubbedComponentError as exc:
            message = str(exc)
            assert "sql" in message
            assert "embeddings" in message
            assert "vector_store" in message
        else:
            raise AssertionError("stubbed local backend must be refused")
    finally:
        backend["session"].close()


def test_cli_refuses_hash_embedding_config(tmp_path: Path) -> None:
    config_path = tmp_path / "stub.yaml"
    config_path.write_text(
        "\n".join(
            [
                "model: mock",
                "provider: mock",
                "temperature: 0",
                "seeds: [1]",
                "embedding_model: hash",
                "chunk_size: 0",
                "top_k: 5",
                "split: all",
                "modes: [enforced]",
                "ablation:",
                "  filter_stage: pre",
                '  reranker: "off"',
                '  guardrail: "on"',
                '  cache_scoping: "on"',
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    code = main(
        [
            "--config",
            str(config_path),
            "--limit",
            "1",
            "--modes",
            "enforced",
            "--out",
            str(tmp_path / "out"),
        ]
    )
    assert code == 2


def test_memory_store_is_detected_as_stub() -> None:
    store = VectorStore(QdrantClient(":memory:"), "eval_docs", HashEmbedder())
    settings = official_settings("enforced", {"embedding_model": "intfloat/multilingual-e5-small"})
    components = describe_components(settings, store)
    assert components["vector_store"] == "stub"
    assert components["embeddings"] == "stub"
