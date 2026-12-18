import asyncio
from contextlib import asynccontextmanager

import httpx
from azure.identity import (
    AzureCliCredential,
    DefaultAzureCredential,
    InteractiveBrowserCredential,
    ManagedIdentityCredential,
)
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client

from . import config


def build_credential(mode: str):
    if mode == "managed_identity":
        return ManagedIdentityCredential(client_id=config.MANAGED_IDENTITY_CLIENT_ID)
    if mode == "browser":
        return InteractiveBrowserCredential(tenant_id=config.AZURE_TENANT_ID)
    if mode == "default":
        return DefaultAzureCredential(
            exclude_interactive_browser_credential=False,
            visual_studio_code_tenant_id=config.AZURE_TENANT_ID,
        )
    return AzureCliCredential(tenant_id=config.AZURE_TENANT_ID)


_credential = build_credential(config.AUTH_MODE)


async def fabric_token() -> str:
    """Bearer token for the signed-in user (azure-identity caches and refreshes it)."""
    token = await asyncio.to_thread(_credential.get_token, config.FABRIC_SCOPE)
    return token.token


async def list_semantic_models(workspace_id: str) -> list[dict]:
    """List semantic models in a workspace through the Fabric REST API."""
    headers = {"Authorization": f"Bearer {await fabric_token()}"}
    url = f"{config.FABRIC_API_URL}/workspaces/{workspace_id}/semanticModels"
    models: list[dict] = []
    async with httpx.AsyncClient(timeout=30) as client:
        params: dict = {}
        while True:
            resp = await client.get(url, headers=headers, params=params)
            if resp.status_code == 404:
                raise PermissionError(
                    "Workspace not found or the signed-in account has no access to it "
                    "(check FABRIC_WORKSPACE_ID, AZURE_TENANT_ID and which account you used to sign in)."
                )
            resp.raise_for_status()
            body = resp.json()
            for m in body.get("value", []):
                models.append(
                    {
                        "id": m["id"],
                        "name": m.get("displayName", ""),
                        "description": m.get("description", "") or "",
                    }
                )
            token = body.get("continuationToken")
            if not token:
                return models
            params = {"continuationToken": token}


@asynccontextmanager
async def mcp_session():
    """Open a session to the remote Fabric (Power BI) MCP server with a fresh token."""
    headers = {"Authorization": f"Bearer {await fabric_token()}"}
    async with streamablehttp_client(config.FABRIC_MCP_URL, headers=headers) as (read, write, _):
        async with ClientSession(read, write) as session:
            await session.initialize()
            yield session
