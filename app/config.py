import os
from dotenv import load_dotenv

load_dotenv()


def _bool(name: str, default: bool) -> bool:
    return os.getenv(name, str(default)).strip().lower() in ("1", "true", "yes", "on")


FABRIC_WORKSPACE_ID = os.getenv("FABRIC_WORKSPACE_ID", "").strip()
FABRIC_MCP_URL = os.getenv("FABRIC_MCP_URL", "https://api.fabric.microsoft.com/v1/mcp/powerbi").strip()
FABRIC_SCOPE = os.getenv("FABRIC_SCOPE", "https://api.fabric.microsoft.com/.default").strip()
FABRIC_API_URL = os.getenv("FABRIC_API_URL", "https://api.fabric.microsoft.com/v1").strip().rstrip("/")

AUTH_MODE = os.getenv("AUTH_MODE", "cli").strip().lower()
AZURE_TENANT_ID = os.getenv("AZURE_TENANT_ID", "").strip() or None

# Client ID of a user-assigned managed identity (leave empty for system-assigned)
MANAGED_IDENTITY_CLIENT_ID = os.getenv("MANAGED_IDENTITY_CLIENT_ID", "").strip() or None
# How to authenticate to Azure OpenAI: "managed_identity", or "same" to reuse the AUTH_MODE credential
AOAI_AUTH_MODE = os.getenv("AZURE_OPENAI_AUTH_MODE", "same").strip().lower()

AOAI_ENDPOINT = os.getenv("AZURE_OPENAI_ENDPOINT", "").strip()
AOAI_DEPLOYMENT = os.getenv("AZURE_OPENAI_DEPLOYMENT", "").strip()
AOAI_API_VERSION = os.getenv("AZURE_OPENAI_API_VERSION", "2024-10-21").strip()

ENABLE_GENERATE_QUERY = _bool("ENABLE_GENERATE_QUERY", False)
MAX_TOOL_ROUNDS = int(os.getenv("MAX_TOOL_ROUNDS", "10"))
MAX_TOOL_RESULT_CHARS = 30_000
