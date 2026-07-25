import argparse
import logging
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(PROJECT_ROOT))

from src.legal_rag.ingestion.chunker import chunk_documents
from src.legal_rag.ingestion.loader import load_documents
from src.legal_rag.retrieval.vector_store import (
    add_documents,
    get_collection_stats,
    reset_collection,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger(__name__)


def ingest_file(path: Path) -> int:
    # returns how many chunks got stored
    logger.info(f"Ingesting: {path.name}")
    docs = load_documents(path)
    chunks = chunk_documents(docs)
    add_documents(chunks)
    logger.info(f"Done: {path.name} → {len(chunks)} chunks")
    return len(chunks)


def main():
    parser = argparse.ArgumentParser(description="Ingest legal documents into ChromaDB")
    parser.add_argument("files", nargs="*", help="specific files to ingest")
    parser.add_argument("--all", action="store_true", help="ingest everything in data/raw/")
    parser.add_argument("--reset", action="store_true", help="wipe the vector store first")
    args = parser.parse_args()

    if not args.files and not args.all:
        parser.print_help()
        sys.exit(1)

    if args.reset:
        logger.warning("resetting vector store, deleting everything currently in it")
        reset_collection()

    if args.all:
        raw_dir = PROJECT_ROOT / "data" / "raw"
        files = sorted(
            list(raw_dir.rglob("*.pdf")) +
            list(raw_dir.rglob("*.md")) +
            list(raw_dir.rglob("*.markdown"))
        )
        if not files:
            logger.error(f"No documents found in {raw_dir}")
            sys.exit(1)
        logger.info(f"Found {len(files)} document(s) to ingest.")
    else:
        files = [Path(f) for f in args.files]

    total_chunks = 0
    for f in files:
        try:
            total_chunks += ingest_file(Path(f))
        except Exception as e:
            logger.error(f"Failed to ingest {f}: {e}")

    stats = get_collection_stats()
    logger.info(f"done — added {total_chunks} chunks this run, {stats['total_chunks']} total in store")


if __name__ == "__main__":
    main()