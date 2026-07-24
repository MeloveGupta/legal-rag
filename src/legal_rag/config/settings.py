import os
import warnings
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

# config/settings.py is 3 levels deep so parents[3] gets to the project root
ROOT_DIR = Path(__file__).resolve().parents[3]
RAW_DATA_DIR = ROOT_DIR / "data" / "raw"
PROCESSED_DATA_DIR = ROOT_DIR / "data" / "processed"

NVIDIA_API_KEY = os.getenv("NVIDIA_API_KEY")
NVIDIA_MODEL_NAME = os.getenv("NVIDIA_MODEL_NAME", "nvidia/nemotron-3-ultra-550b-a55b")
NVIDIA_BASE_URL = os.getenv("NVIDIA_BASE_URL", "https://integrate.api.nvidia.com/v1")

EMBEDDING_MODEL_NAME = os.getenv("EMBEDDING_MODEL_NAME", "BAAI/bge-large-en-v1.5")

CHROMA_DB_PATH = os.getenv("CHROMA_DB_PATH", str(ROOT_DIR / "chroma_db"))
CHROMA_COLLECTION_NAME = "legal_documents"

TOP_K_RESULTS = int(os.getenv("TOP_K_RESULTS", "5"))
CHUNK_SIZE = int(os.getenv("CHUNK_SIZE", "700"))
CHUNK_OVERLAP = int(os.getenv("CHUNK_OVERLAP", "100"))

if not NVIDIA_API_KEY:
    warnings.warn("NVIDIA_API_KEY not set, LLM calls will fail")