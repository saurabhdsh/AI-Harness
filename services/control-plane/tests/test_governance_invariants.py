"""Editable Invariant Governance Model — controls + guardrails."""

from __future__ import annotations

import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_get_and_update_invariant_policy(client: AsyncClient):
    got = await client.get("/api/v1/governance/invariants")
    assert got.status_code == 200, got.text
    body = got.json()
    assert body["name"] == "Invariant Governance Model"
    assert len(body["controls"]) >= 6
    assert body["guardrails"]["block_promote_on_invariant_fail"] is True

    owner = next(c for c in body["controls"] if c["id"] == "inv-owner")
    patched = await client.put(
        "/api/v1/governance/invariants",
        json={
            "controls": [
                {
                    "id": "inv-owner",
                    "enabled": True,
                    "severity": "should",
                    "statement": "Owner required for accountability (retuned).",
                },
                {"id": "inv-domain", "enabled": False},
            ],
            "guardrails": {
                "block_promote_on_invariant_fail": True,
                "block_promote_on_invariant_warn": True,
                "require_eval_environments": ["prod", "production"],
                "require_domain": False,
                "custom_rules": [
                    {
                        "id": "pii-tag",
                        "label": "PII classification tag",
                        "severity": "must",
                        "statement": "Agents touching PII must set metadata.pii=true",
                        "enabled": True,
                        "check_type": "metadata",
                        "metadata_key": "pii",
                    }
                ],
            },
        },
    )
    assert patched.status_code == 200, patched.text
    out = patched.json()
    owner2 = next(c for c in out["controls"] if c["id"] == "inv-owner")
    assert owner2["severity"] == "should"
    assert "retuned" in owner2["statement"]
    domain = next(c for c in out["controls"] if c["id"] == "inv-domain")
    assert domain["enabled"] is False
    assert out["guardrails"]["block_promote_on_invariant_warn"] is True
    assert out["guardrails"]["custom_rules"][0]["metadata_key"] == "pii"

    # Catalog endpoint only returns enabled controls
    catalog = await client.get("/api/v1/architecture/invariants")
    assert catalog.status_code == 200
    cat_ids = {c["id"] for c in catalog.json()["controls"]}
    assert "inv-owner" in cat_ids
    assert "inv-domain" not in cat_ids

    # Scoring respects disabled domain control
    agent = await client.post(
        "/api/v1/agents",
        json={
            "name": "Gov Edit Agent",
            "framework": "langgraph",
            "invoke_url": "http://127.0.0.1:8090/invoke",
            "owner": "gov",
            "risk_class": "low",
            "environment": "dev",
        },
    )
    assert agent.status_code == 201, agent.text
    agent_id = agent.json()["id"]
    report = await client.get(f"/api/v1/architecture/conformance/agents/{agent_id}")
    assert report.status_code == 200
    check_ids = {c["id"] for c in report.json()["checks"]}
    assert "inv-domain" not in check_ids
    assert "custom:pii-tag" in check_ids
    pii = next(c for c in report.json()["checks"] if c["id"] == "custom:pii-tag")
    assert pii["status"] == "fail"

    _ = owner  # lint quiet
