"""Build the optional pgvector index from the local knowledge base."""

from pathlib import Path

from dotenv import load_dotenv

from RAG.config import RAGConfig
from RAG.rag_retriever import _build_embedding_model


def build_index(config: RAGConfig | None = None) -> int:
    """Load Markdown files, split them, and upsert chunks to pgvector."""
    from langchain_community.document_loaders import DirectoryLoader, TextLoader
    from langchain_postgres import PGVector
    from langchain_text_splitters import RecursiveCharacterTextSplitter

    project_root = Path(__file__).resolve().parent.parent
    load_dotenv(project_root / ".env")
    cfg = config or RAGConfig()

    documents = DirectoryLoader(
        cfg.loading.knowledge_base_dir,
        glob=cfg.loading.text_glob,
        loader_cls=TextLoader,
        loader_kwargs={"encoding": cfg.loading.text_encoding},
        show_progress=True,
    ).load()
    if not documents:
        raise FileNotFoundError(f"No knowledge-base documents found in {cfg.loading.knowledge_base_dir}")

    chunking = cfg.chunking
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunking.chunk_size,
        chunk_overlap=chunking.chunk_overlap,
        add_start_index=chunking.add_start_index,
        strip_whitespace=chunking.strip_whitespace,
        keep_separator=chunking.keep_separator,
        separators=chunking.separators,
        is_separator_regex=chunking.is_separator_regex,
    )
    chunks = splitter.split_documents(documents)

    vector_store = cfg.vector_store
    PGVector.from_documents(
        documents=chunks,
        embedding=_build_embedding_model(cfg),
        collection_name=vector_store.collection_name,
        connection=vector_store.connection_string,
        distance_strategy=vector_store.distance_strategy,
        pre_delete_collection=vector_store.pre_delete_collection,
    )
    return len(chunks)


def main() -> None:
    count = build_index()
    print(f"Indexed {count} chunks into the configured pgvector collection.")


if __name__ == "__main__":
    main()
