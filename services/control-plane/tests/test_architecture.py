"""Applied Architecture Studio — seed, packages, conformance."""

from __future__ import annotations

import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_architecture_seed_and_list(client: AsyncClient):
    seed = await client.post("/api/v1/architecture/seed")
    assert seed.status_code == 200, seed.text
    body = seed.json()
    assert body["principles_upserted"] >= 8
    assert body["patterns_upserted"] >= 4
    assert body["packages_upserted"] >= 2

    principles = await client.get("/api/v1/architecture/principles")
    assert principles.status_code == 200
    slugs = {p["slug"] for p in principles.json()}
    assert "identity-first" in slugs
    assert "observability-by-default" in slugs

    patterns = await client.get("/api/v1/architecture/patterns")
    assert patterns.status_code == 200
    assert any(p["slug"] == "federated-platform-agent" for p in patterns.json())

    packages = await client.get("/api/v1/architecture/packages")
    assert packages.status_code == 200
    pkgs = packages.json()
    assert len(pkgs) >= 2
    fed = next(p for p in pkgs if p["slug"] == "federated-platform-agent")
    assert fed["connect_plan"]["connector_type"] == "aws_bedrock_agentcore"
    assert "checklist" in fed["build_guide"]


@pytest.mark.asyncio
async def test_package_crud(client: AsyncClient):
    await client.post("/api/v1/architecture/seed")
    created = await client.post(
        "/api/v1/architecture/packages",
        json={
            "name": "Custom Package",
            "slug": "custom-pkg-test",
            "description": "Test package",
            "principle_slugs": ["identity-first"],
            "pattern_slugs": ["tool-using-agent"],
            "build_guide": {"checklist": ["Step one"]},
            "connect_plan": {"connector_type": "generic_rest", "steps": ["Connect"]},
            "run_profile": {"requires_owner": True},
        },
    )
    assert created.status_code == 201, created.text
    pkg_id = created.json()["id"]

    patched = await client.patch(
        f"/api/v1/architecture/packages/{pkg_id}",
        json={"description": "Updated desc"},
    )
    assert patched.status_code == 200
    assert patched.json()["description"] == "Updated desc"

    got = await client.get(f"/api/v1/architecture/packages/{pkg_id}")
    assert got.status_code == 200
    assert got.json()["slug"] == "custom-pkg-test"


@pytest.mark.asyncio
async def test_attach_and_conformance(client: AsyncClient):
    await client.post("/api/v1/architecture/seed")
    packages = (await client.get("/api/v1/architecture/packages")).json()
    pkg = next(p for p in packages if p["slug"] == "domain-ad-code-agent")

    agent = await client.post(
        "/api/v1/agents",
        json={
            "name": "AD Conformance Agent",
            "framework": "langgraph",
            "invoke_url": "http://127.0.0.1:8090/invoke",
            "lifecycle_state": "registered",
            "owner": "qa",
            "domain": "AD",
            "risk_class": "medium",
        },
    )
    assert agent.status_code == 201, agent.text
    agent_id = agent.json()["id"]

    # Before attach — invariants still score every agent
    before = await client.get(f"/api/v1/architecture/conformance/agents/{agent_id}")
    assert before.status_code == 200
    before_body = before.json()
    assert before_body["status"] in {"pass", "warn", "fail"}
    assert before_body["invariant_score"] > 0
    inv_ids = {c["id"] for c in before_body["checks"] if c.get("layer") == "invariant"}
    assert "inv-owner" in inv_ids
    assert "inv-identity" in inv_ids

    attached = await client.post(
        f"/api/v1/architecture/agents/{agent_id}/attach",
        json={"package_id": pkg["id"]},
    )
    assert attached.status_code == 200, attached.text
    assert attached.json()["architecture_package_id"] == pkg["id"]

    after = await client.get(f"/api/v1/architecture/conformance/agents/{agent_id}")
    assert after.status_code == 200
    report = after.json()
    assert report["package_slug"] == "domain-ad-code-agent"
    assert report["score"] > 0
    assert report["status"] in {"pass", "warn", "fail"}
    check_ids = {c["id"] for c in report["checks"]}
    assert "inv-owner" in check_ids
    assert "invoke_url" in check_ids

    catalog = await client.get("/api/v1/architecture/invariants")
    assert catalog.status_code == 200
    assert catalog.json()["name"] == "Invariant Governance Model"
    assert len(catalog.json()["controls"]) >= 6

    estate = await client.get("/api/v1/architecture/conformance")
    assert estate.status_code == 200
    assert estate.json()["total_agents"] >= 1
    assert estate.json()["scored_agents"] >= 1
    assert "invariant_average_score" in estate.json()

    overview = await client.get("/api/v1/architecture/overview")
    assert overview.status_code == 200
    assert overview.json()["packages"] >= 2
    assert "conformance" in overview.json()

    mission = await client.get("/api/v1/mission/overview")
    assert mission.status_code == 200
    assert "architecture_conformance" in mission.json()
