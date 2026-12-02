"""AWS Bedrock AgentCore Harness connector tests."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest
from httpx import AsyncClient

from app.connectors.aws_bedrock_agentcore import AWSBedrockAgentCoreConnector
from app.connectors.base import InvokeRequest
from app.connectors.registry import get_connector, list_connector_types


def test_agentcore_in_registry():
    ids = {c["id"] for c in list_connector_types()}
    assert "aws_bedrock_agentcore" in ids
    conn = get_connector(
        "aws_bedrock_agentcore",
        base_url="https://bedrock-agentcore.ap-southeast-2.amazonaws.com",
    )
    assert isinstance(conn, AWSBedrockAgentCoreConnector)
    assert conn.region == "ap-southeast-2"


def test_region_from_bare_and_host():
    assert (
        AWSBedrockAgentCoreConnector(
            base_url="ap-southeast-2"
        ).region
        == "ap-southeast-2"
    )
    assert (
        AWSBedrockAgentCoreConnector(
            base_url="https://bedrock-agentcore.us-west-2.amazonaws.com"
        ).region
        == "us-west-2"
    )


@pytest.mark.asyncio
async def test_agentcore_requires_credentials():
    conn = AWSBedrockAgentCoreConnector(base_url="ap-southeast-2", secret_ref=None)
    with patch.object(conn, "_credentials_present", return_value=False):
        with pytest.raises(PermissionError):
            await conn.authenticate()


@pytest.mark.asyncio
async def test_discover_lists_harnesses():
    conn = AWSBedrockAgentCoreConnector(
        base_url="ap-southeast-2", secret_ref="env:aws"
    )
    mock_client = MagicMock()
    mock_client.list_harnesses.return_value = {
        "harnesses": [
            {
                "harnessId": "Keel_Test_Agent-J2mtuhWLWw",
                "harnessName": "Keel_Test_Agent",
                "arn": (
                    "arn:aws:bedrock-agentcore:ap-southeast-2:768396624047:"
                    "harness/Keel_Test_Agent-J2mtuhWLWw"
                ),
                "status": "READY",
                "harnessVersion": "1",
            }
        ]
    }

    with patch.object(conn, "authenticate", return_value=True), patch.object(
        conn, "_client", return_value=mock_client
    ):
        agents = await conn.discover_agents()

    assert len(agents) == 1
    assert agents[0].external_id == "Keel_Test_Agent-J2mtuhWLWw"
    assert agents[0].name == "Keel_Test_Agent"
    assert agents[0].framework == "bedrock_agentcore"
    assert "harness/" in agents[0].metadata["arn"]


@pytest.mark.asyncio
async def test_invoke_harness_streams_text():
    conn = AWSBedrockAgentCoreConnector(
        base_url="ap-southeast-2", secret_ref="env:aws"
    )
    mock_client = MagicMock()
    mock_client.invoke_harness.return_value = {
        "stream": [
            {"contentBlockDelta": {"delta": {"text": "Hello "}}},
            {"contentBlockDelta": {"delta": {"text": "from AgentCore"}}},
            {"messageStop": {"stopReason": "end_turn"}},
        ]
    }

    with patch.object(conn, "authenticate", return_value=True), patch.object(
        conn, "_client", return_value=mock_client
    ), patch.object(
        conn,
        "_resolve_arn",
        return_value="arn:aws:bedrock-agentcore:ap-southeast-2:123:harness/Keel_Test_Agent-J2mtuhWLWw",
    ):
        resp = await conn.invoke_agent(
            InvokeRequest(
                external_id="Keel_Test_Agent-J2mtuhWLWw",
                input={"prompt": "hi"},
                config={"session_id": "x" * 36},
            )
        )

    assert resp.output["text"] == "Hello from AgentCore"
    call_kw = mock_client.invoke_harness.call_args.kwargs
    assert "harnessArn" in call_kw
    assert len(call_kw["runtimeSessionId"]) >= 33


@pytest.mark.asyncio
async def test_delete_and_deploy_lifecycle():
    conn = AWSBedrockAgentCoreConnector(
        base_url="ap-southeast-2", secret_ref="env:aws"
    )
    mock_client = MagicMock()
    mock_client.get_harness.return_value = {
        "harness": {
            "harnessId": "Keel_Test_Agent-J2mtuhWLWw",
            "harnessVersion": "2",
            "arn": "arn:aws:bedrock-agentcore:ap-southeast-2:123:harness/Keel_Test_Agent-J2mtuhWLWw",
        }
    }
    mock_client.list_harness_endpoints.return_value = {
        "endpoints": [
            {
                "endpointName": "DEFAULT",
                "liveVersion": "1",
                "targetVersion": "1",
            }
        ]
    }
    mock_client.update_harness_endpoint.return_value = {
        "endpoint": {"liveVersion": "2", "targetVersion": "2"}
    }

    with patch.object(conn, "authenticate", return_value=True), patch.object(
        conn, "_client", return_value=mock_client
    ):
        deployed = await conn.deploy({"external_id": "Keel_Test_Agent-J2mtuhWLWw"})
        deleted = await conn.delete_from_source("Keel_Test_Agent-J2mtuhWLWw")

    assert deployed["operation"] == "deploy"
    assert deployed["version"] == "2"
    assert deleted["deleted"] is True
    mock_client.delete_harness.assert_called_once()


@pytest.mark.asyncio
async def test_frameworks_lists_agentcore(client: AsyncClient):
    res = await client.get("/api/v1/onboarding/frameworks")
    assert res.status_code == 200
    ids = {c["id"] for c in res.json().get("connectors", [])}
    assert "aws_bedrock_agentcore" in ids
