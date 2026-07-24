import bisect
import logging
import re
from collections import defaultdict
from typing import List, Tuple

import tiktoken
from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter

from src.legal_rag.config.settings import CHUNK_OVERLAP, CHUNK_SIZE

logger = logging.getLogger(__name__)


def _get_token_count(text: str, encoding_name: str = "cl100k_base") -> int:
    encoding = tiktoken.get_encoding(encoding_name)
    return len(encoding.encode(text))


def _get_bge_token_count(text: str) -> int:
    # tiktoken counts differently than BGE's own tokenizer, and BGE has a hard 512 limit that silently truncates past it with no error. need this separate count to actually catch that.
    from src.legal_rag.retrieval.embedder import get_embeddings
    tokenizer = get_embeddings()._client.tokenizer
    return len(tokenizer.encode(text))


_BGE_SAFE_TOKEN_LIMIT = 480


def _merge_page_documents(documents: List[Document]) -> List[Document]:
    groups: dict = defaultdict(list)
    for doc in documents:
        groups[doc.metadata.get("source", "unknown")].append(doc)

    merged_docs = []
    for source, pages in groups.items():
        pages.sort(key=lambda d: d.metadata.get("page", 0))
        full_text = ""
        for page in pages:
            page_num = page.metadata.get("page", "?")
            full_text += f"\n\n[PAGE {page_num}]\n{page.page_content.strip()}"

        merged_docs.append(Document(
            page_content=full_text.strip(),
            metadata={
                **pages[0].metadata,
                "total_pages": len(pages),
                "page": 1,
            }
        ))

    logger.info(f"Merged {len(documents)} pages from {len(merged_docs)} source file(s)")
    return merged_docs


def _build_page_offset_index(full_text: str) -> List[Tuple[int, int]]:
    return [
        (m.start(), int(m.group(1)))
        for m in re.finditer(r'\[PAGE (\d+)\]', full_text)
    ]


def _page_for_offset(offset_index: List[Tuple[int, int]], char_offset: int) -> int:
    if not offset_index:
        return 1
    offsets_only = [o for o, _ in offset_index]
    idx = bisect.bisect_right(offsets_only, char_offset) - 1
    return offset_index[max(idx, 0)][1]


def _clean_page_markers(text: str) -> str:
    return re.sub(r'\[PAGE \d+\]\n?', '', text).strip()


# matches "14. Equality before law.-" and "103.(1) Whoever..." had to add the space-before-period case later bc CPC does "11 . Res judicata"
_SECTION_BOUNDARY_RE = re.compile(r'\n(?=\d{1,3}[A-Z]?\s?\.(?:\s|\(|[A-Z]))')

# footnotes like "2. Ins. by s. 94, ibid." look identical to real section numbers and were getting picked up as boundaries, messing up whatever section they landed inside
_FOOTNOTE_MARKER_RE = re.compile(
    r'^(?:Ins\.|Subs\.|Omitted|ibid|w\.e\.f\.|vide Notif|Rep\. by|Clause)',
    re.IGNORECASE,
)

# without this, schedules/forms at the end of a doc that the regex above doesn't catch just keep merging into one giant chunk. found one that hit 49k tokens before i added this cap
_MAX_SECTION_BLOCK_TOKENS_MULTIPLIER = 3


def _split_by_section_boundary(text: str) -> List[str]:
    matches = list(_SECTION_BOUNDARY_RE.finditer(text))

    real_positions = []
    for m in matches:
        pos = m.start()
        peek = text[pos:pos + 120].lstrip('\n')
        after_number = re.sub(r'^\d{1,3}[A-Z]?\s?\.\s*', '', peek)
        if _FOOTNOTE_MARKER_RE.match(after_number):
            continue
        real_positions.append(pos)

    if not real_positions:
        return [text]

    blocks = []
    if real_positions[0] > 0:
        blocks.append(text[:real_positions[0]])
    for i, pos in enumerate(real_positions):
        end = real_positions[i + 1] if i + 1 < len(real_positions) else len(text)
        blocks.append(text[pos:end])
    return [b.strip() for b in blocks if b.strip()]


def chunk_documents(
    documents: List[Document],
    chunk_size: int = CHUNK_SIZE,
    chunk_overlap: int = CHUNK_OVERLAP,
    merge_pages: bool = True,
) -> List[Document]:
    is_pdf = any(doc.metadata.get("file_type") == "pdf" for doc in documents)
    docs_to_chunk = _merge_page_documents(documents) if (merge_pages and is_pdf) else documents

    splitter = RecursiveCharacterTextSplitter.from_tiktoken_encoder(
        model_name="gpt-4",
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        separators=["\n\n", "\n", ".", " ", ""],
    )

    all_chunks: List[Document] = []

    for doc_index, doc in enumerate(docs_to_chunk):
        full_text = doc.page_content
        offset_index = _build_page_offset_index(full_text)

        section_blocks = _split_by_section_boundary(full_text)
        raw_chunks: List[str] = []
        max_block_tokens = chunk_size * _MAX_SECTION_BLOCK_TOKENS_MULTIPLIER
        for block in section_blocks:
            if _get_token_count(block) <= max_block_tokens:
                raw_chunks.append(block)
            else:
                raw_chunks.extend(splitter.split_text(block))

        logger.info(
            f"Document {doc_index + 1}/{len(docs_to_chunk)} "
            f"({doc.metadata.get('file_name', doc.metadata.get('source', 'unknown'))}) "
            f"→ {len(raw_chunks)} section-level blocks"
        )

        doc_chunks: List[Document] = []
        cursor = 0

        for chunk_text in raw_chunks:
            # splitter strips whitespace so an exact match can fail, use a prefix instead to find where this chunk sits in the original
            search_key = chunk_text[:80]
            start = full_text.find(search_key, cursor)
            if start == -1:
                start = full_text.find(search_key)
            if start == -1:
                start = cursor

            page_num = _page_for_offset(offset_index, start)
            cursor = start + 1

            clean_text = _clean_page_markers(chunk_text)

            # a chunk can pass the tiktoken check above and still be too big for BGE, so double check against its actual tokenizer
            if _get_bge_token_count(clean_text) > _BGE_SAFE_TOKEN_LIMIT:
                bge_splitter = RecursiveCharacterTextSplitter(
                    chunk_size=_BGE_SAFE_TOKEN_LIMIT,
                    chunk_overlap=50,
                    length_function=_get_bge_token_count,
                    separators=["\n\n", "\n", ".", " ", ""],
                )
                sub_pieces = bge_splitter.split_text(clean_text)
            else:
                sub_pieces = [clean_text]

            for sub_text in sub_pieces:
                doc_chunks.append(Document(
                    page_content=sub_text,
                    metadata={
                        **doc.metadata,
                        "token_count": _get_token_count(sub_text),
                        "page": page_num,
                    },
                ))

        # has to happen after the BGE split above since one raw chunk can turn into several final ones
        for i, c in enumerate(doc_chunks):
            c.metadata["chunk_index"] = i
            c.metadata["total_chunks"] = len(doc_chunks)

        logger.info(f"  → {len(doc_chunks)} final chunks after BGE safety-net pass")
        all_chunks.extend(doc_chunks)

    logger.info(f"Chunking complete: {len(documents)} page(s) → {len(all_chunks)} total chunks")
    return all_chunks