"""AWS Bedrock AgentCore Harness connector — discovery, invoke, lifecycle.

Replaces Classic Bedrock Agents for new AWS accounts (Agents Classic is maintenance-only).
Control plane: bedrock-agentcore-control (List/Get/Update/Delete Harness + endpoints)
Data plane:    bedrock-agentcore (InvokeHarness)
"""

from __future__ import annotations

import os
import re
import time
import uuid
from typing import Any

from app.connectors.base import (
    CapabilityManifest,
    DiscoveredAgent,
    InvokeRequest,
    InvokeResponse,
    UnsupportedOperationError,
)

_REGION_RE = re.compile(
    r"(?:bedrock-agentcore|agentcore)\.([a-z0-9-]+)\.amazonaws\.com",
    re.IGNORECASE,
)
_BARE_REGION_RE = re.compile(r"^[a-z]{2}-[a-z]+-\d+$")


class AWSBedrockAgentCoreConnector:
    connector_type = "aws_bedrock_agentcore"

    def __init__(
        self,
        base_url: str = "",
        secret_ref: str | None = None,
        *,
        region: str | None = None,
        **_: Any,
    ):
        self.base_url = (base_url or "").rstrip("/")
        self.secret_ref = secret_ref
        self.region = (
            region
            or self._region_from_base_url(self.base_url)
            or os.getenv("AWS_REGION")
            or os.getenv("AWS_DEFAULT_REGION")
            or "us-east-1"
        )
        self._endpoint_name = (
            os.getenv("BEDROCK_AGENTCORE_ENDPOINT") or "DEFAULT"
        )

    @staticmethod
    def _region_from_base_url(base_url: str) -> str | None:
        if not base_url:
            return None
        raw = base_url.replace("https://", "").replace("http://", "").split("/")[0]
        if _BARE_REGION_RE.match(raw):
            return raw
        m = _REGION_RE.search(base_url)
        return m.group(1) if m else None

    def _credentials_present(self) -> bool:
        return bool(
            self.secret_ref
            or os.getenv("AWS_ACCESS_KEY_ID")
            or os.getenv("AWS_PROFILE")
            or os.getenv("AWS_WEB_IDENTITY_TOKEN_FILE")
        )

    def _client(self, service: str = "bedrock-agentcore-control"):
        try:
            import boto3  # type: ignore
        except ImportError as exc:
            raise RuntimeError(
                "boto3 is not installed. Install boto3 to enable AgentCore operations."
            ) from exc
        return boto3.client(service, region_name=self.region)

    @staticmethod
    def _session_id(override: str | None = None) -> str:
        # AgentCore requires runtimeSessionId length 33–100
        if override and len(override) >= 33:
            return override
        return f"keel-{uuid.uuid4().hex}"

    @staticmethod
    def _harness_id_from_external(external_id: str) -> str:
        # Accept full ARN or bare harness id
        if ":harness/" in external_id:
            return external_id.rsplit("/", 1)[-1]
        return external_id

    def _arn_for(self, harness_id: str, arn: str | None = None) -> str:
        if arn:
            return arn
        if harness_id.startswith("arn:"):
            return harness_id
        account = os.getenv("AWS_ACCOUNT_ID") or ""
        if account:
            return (
                f"arn:aws:bedrock-agentcore:{self.region}:{account}:harness/{harness_id}"
            )
        # Caller must have stored ARN in metadata; resolve via GetHarness
        return harness_id

    async def authenticate(self) -> bool:
        if not self._credentials_present():
            raise PermissionError(
                "AWS AgentCore credentials not available. Set secret_ref or "
                "AWS_ACCESS_KEY_ID / AWS_PROFILE / workload identity."
            )
        return True

    async def get_capabilities(self) -> CapabilityManifest:
        return CapabilityManifest(
            discovery=True,
            metadata=True,
            invocation=True,
            telemetry=True,
            evaluation=False,
            deployment=True,
            rollback=True,
            suspension=True,
            resume=True,
            restart=True,
            delete_source=True,
            tool_inspection=False,
            credential_requirements=[
                "aws_credentials_or_secret_ref",
                "bedrock-agentcore:ListHarnesses",
                "bedrock-agentcore:InvokeHarness",
            ],
            restrictions=[
                "Targets AgentCore Harnesses (not Classic Bedrock Agents)",
                "suspend deletes the DEFAULT harness endpoint; resume recreates it",
                "delete_from_source permanently deletes the harness in AWS",
            ],
        )

    async def discover_agents(self) -> list[DiscoveredAgent]:
        await self.authenticate()
        client = self._client("bedrock-agentcore-control")
        try:
            agents: list[DiscoveredAgent] = []
            token: str | None = None
            while True:
                kwargs: dict[str, Any] = {"maxResults": 100}
                if token:
                    kwargs["nextToken"] = token
                page = client.list_harnesses(**kwargs)
                for summary in page.get("harnesses") or []:
                    hid = str(summary.get("harnessId") or "")
                    if not hid:
                        continue
                    agents.append(
                        DiscoveredAgent(
                            external_id=hid,
                            name=str(summary.get("harnessName") or hid),
                            framework="bedrock_agentcore",
                            invoke_url=None,
                            metadata={
                                "status": summary.get("status"),
                                "arn": summary.get("arn"),
                                "harness_version": summary.get("harnessVersion"),
                                "updated": str(summary.get("updatedAt") or ""),
                                "region": self.region,
                                "connector": "aws_bedrock_agentcore",
                                "kind": "harness",
                            },
                        )
                    )
                token = page.get("nextToken")
                if not token:
                    break
            return agents
        except Exception as exc:  # noqa: BLE001
            raise RuntimeError(f"AgentCore ListHarnesses failed: {exc}") from exc

    async def get_agent_metadata(self, external_id: str) -> dict[str, Any]:
        await self.authenticate()
        hid = self._harness_id_from_external(external_id)
        client = self._client("bedrock-agentcore-control")
        try:
            got = client.get_harness(harnessId=hid)
            harness = got.get("harness") or got
            return {
                "external_id": hid,
                "name": harness.get("harnessName") or hid,
                "status": harness.get("status"),
                "framework": "bedrock_agentcore",
                "metadata": {
                    "arn": harness.get("arn"),
                    "harness_version": harness.get("harnessVersion"),
                    "runtime": (harness.get("environment") or {}),
                    "region": self.region,
                    "raw": {
                        k: harness.get(k)
                        for k in (
                            "harnessId",
                            "harnessName",
                            "arn",
                            "status",
                            "harnessVersion",
                            "executionRoleArn",
                            "createdAt",
                            "updatedAt",
                        )
                        if k in harness
                    },
                },
            }
        except Exception as exc:  # noqa: BLE001
            raise RuntimeError(f"AgentCore GetHarness failed: {exc}") from exc

    def _resolve_arn(self, external_id: str, config: dict | None = None) -> str:
        cfg = config or {}
        if cfg.get("harness_arn"):
            return str(cfg["harness_arn"])
        hid = self._harness_id_from_external(external_id)
        if external_id.startswith("arn:"):
            return external_id
        client = self._client("bedrock-agentcore-control")
        got = client.get_harness(harnessId=hid)
        harness = got.get("harness") or got
        arn = harness.get("arn")
        if not arn:
            raise RuntimeError(f"No ARN returned for harness {hid}")
        return str(arn)

    @staticmethod
    def _input_to_text(payload: dict[str, Any]) -> str:
        if not payload:
            return ""
        for key in ("input", "query", "prompt", "message", "text"):
            if key in payload and payload[key] is not None:
                val = payload[key]
                return val if isinstance(val, str) else str(val)
        return str(payload)

    @staticmethod
    def _collect_stream_text(stream: Any) -> tuple[str, list[str], dict[str, Any]]:
        chunks: list[str] = []
        errors: list[str] = []
        meta: dict[str, Any] = {}
        if stream is None:
            return "", errors, meta
        # boto3 may return EventStream iterable or already-list
        for event in stream:
            if not isinstance(event, dict):
                continue
            if "contentBlockDelta" in event:
                delta = (event.get("contentBlockDelta") or {}).get("delta") or {}
                if "text" in delta:
                    chunks.append(str(delta["text"]))
                elif isinstance(delta.get("reasoningContent"), dict):
                    text = delta["reasoningContent"].get("text")
                    if text:
                        chunks.append(str(text))
            elif "runtimeClientError" in event:
                errors.append(
                    str((event.get("runtimeClientError") or {}).get("message") or event)
                )
            elif "metadata" in event:
                meta = event.get("metadata") or meta
            elif "messageStop" in event:
                meta["stopReason"] = (event.get("messageStop") or {}).get("stopReason")
        return "".join(chunks), errors, meta

    async def invoke_agent(self, request: InvokeRequest) -> InvokeResponse:
        await self.authenticate()
        external_id = request.external_id
        if not external_id:
            raise ValueError("AgentCore invoke requires external_id (harness id or ARN)")
        cfg = request.config or {}
        arn = self._resolve_arn(external_id, cfg)
        session_id = self._session_id(cfg.get("session_id") or cfg.get("runtime_session_id"))
        qualifier = cfg.get("qualifier") or cfg.get("endpoint") or self._endpoint_name
        text = self._input_to_text(request.input or {})
        client = self._client("bedrock-agentcore")
        try:
            kwargs: dict[str, Any] = {
                "harnessArn": arn,
                "runtimeSessionId": session_id,
                "messages": [
                    {"role": "user", "content": [{"text": text}]},
                ],
            }
            if qualifier:
                kwargs["qualifier"] = qualifier
            if cfg.get("user_id") or cfg.get("runtime_user_id"):
                # Passed as request header via boto3 param when supported
                kwargs["runtimeUserId"] = str(cfg.get("user_id") or cfg.get("runtime_user_id"))
            resp = client.invoke_harness(**kwargs)
            stream = resp.get("stream") or resp.get("response") or resp.get("completion")
            out_text, errors, meta = self._collect_stream_text(stream)
            if errors and not out_text:
                raise RuntimeError("; ".join(errors))
            return InvokeResponse(
                output={
                    "text": out_text,
                    "harness_arn": arn,
                    "session_id": session_id,
                    "errors": errors or None,
                    "usage": meta,
                },
                latency_ms=None,
                raw={"provider": "bedrock_agentcore", "qualifier": qualifier},
            )
        except Exception as exc:  # noqa: BLE001
            raise RuntimeError(f"AgentCore InvokeHarness failed: {exc}") from exc

    def _latest_version(self, client: Any, harness_id: str) -> str:
        try:
            got = client.get_harness(harnessId=harness_id)
            harness = got.get("harness") or got
            ver = harness.get("harnessVersion")
            if ver:
                return str(ver)
        except Exception:  # noqa: BLE001
            pass
        try:
            versions = client.list_harness_versions(harnessId=harness_id).get(
                "harnessVersions"
            ) or client.list_harness_versions(harnessId=harness_id).get("versions") or []
            if versions:
                nums = []
                for v in versions:
                    raw = str(v.get("harnessVersion") or v.get("version") or "")
                    try:
                        nums.append(int(raw))
                    except ValueError:
                        continue
                if nums:
                    return str(max(nums))
        except Exception:  # noqa: BLE001
            pass
        return "1"

    def _default_endpoint(self, client: Any, harness_id: str) -> dict[str, Any] | None:
        try:
            page = client.list_harness_endpoints(harnessId=harness_id, maxResults=50)
            for ep in page.get("endpoints") or []:
                if (ep.get("endpointName") or "").upper() == self._endpoint_name.upper():
                    return ep
            endpoints = page.get("endpoints") or []
            return endpoints[0] if endpoints else None
        except Exception:  # noqa: BLE001
            return None

    async def deploy(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Point DEFAULT endpoint at latest (or requested) harness version."""
        await self.authenticate()
        harness_id = self._harness_id_from_external(
            str(payload.get("external_id") or payload.get("agent_id") or "")
        )
        if not harness_id:
            raise ValueError("deploy requires external_id (harness id)")
        client = self._client("bedrock-agentcore-control")
        version = str(payload.get("version") or self._latest_version(client, harness_id))
        endpoint_name = str(payload.get("endpoint") or self._endpoint_name)
        try:
            ep = self._default_endpoint(client, harness_id)
            if ep:
                updated = client.update_harness_endpoint(
                    harnessId=harness_id,
                    endpointName=endpoint_name,
                    targetVersion=version,
                    description=f"KEEL deploy → v{version}",
                )
                action = "endpoint_updated"
                detail = updated.get("endpoint") or {}
            else:
                created = client.create_harness_endpoint(
                    harnessId=harness_id,
                    endpointName=endpoint_name,
                    targetVersion=version,
                    description=f"KEEL deploy → v{version}",
                )
                action = "endpoint_created"
                detail = created.get("endpoint") or created
            return {
                "provider": "bedrock_agentcore",
                "operation": "deploy",
                "harness_id": harness_id,
                "endpoint": endpoint_name,
                "version": version,
                "action": action,
                "live_version": detail.get("liveVersion"),
                "target_version": detail.get("targetVersion"),
            }
        except Exception as exc:  # noqa: BLE001
            raise RuntimeError(f"AgentCore deploy failed: {exc}") from exc

    async def rollback(self, external_id: str, version: str) -> dict[str, Any]:
        await self.authenticate()
        if not version:
            raise ValueError("rollback requires target harness version")
        harness_id = self._harness_id_from_external(external_id)
        client = self._client("bedrock-agentcore-control")
        try:
            client.update_harness_endpoint(
                harnessId=harness_id,
                endpointName=self._endpoint_name,
                targetVersion=str(version),
                description=f"KEEL rollback → v{version}",
            )
            return {
                "provider": "bedrock_agentcore",
                "operation": "rollback",
                "harness_id": harness_id,
                "endpoint": self._endpoint_name,
                "version": version,
            }
        except Exception as exc:  # noqa: BLE001
            raise RuntimeError(f"AgentCore rollback failed: {exc}") from exc

    async def suspend(self, external_id: str) -> dict[str, Any]:
        """Stop invokes by deleting the DEFAULT endpoint (snapshot version first)."""
        await self.authenticate()
        harness_id = self._harness_id_from_external(external_id)
        client = self._client("bedrock-agentcore-control")
        try:
            ep = self._default_endpoint(client, harness_id)
            snapshot = {
                "endpointName": self._endpoint_name,
                "targetVersion": (ep or {}).get("targetVersion")
                or (ep or {}).get("liveVersion")
                or self._latest_version(client, harness_id),
                "description": (ep or {}).get("description") or "",
            }
            deleted = False
            delete_error = None
            if ep:
                try:
                    client.delete_harness_endpoint(
                        harnessId=harness_id,
                        endpointName=ep.get("endpointName") or self._endpoint_name,
                    )
                    deleted = True
                except Exception as exc:  # noqa: BLE001
                    delete_error = str(exc)
            return {
                "provider": "bedrock_agentcore",
                "operation": "suspend",
                "harness_id": harness_id,
                "endpoint_deleted": deleted,
                "snapshot": snapshot,
                "delete_error": delete_error,
            }
        except Exception as exc:  # noqa: BLE001
            raise RuntimeError(f"AgentCore suspend failed: {exc}") from exc

    async def resume(self, external_id: str) -> dict[str, Any]:
        """Recreate DEFAULT endpoint at latest (or snapshot) version."""
        await self.authenticate()
        harness_id = self._harness_id_from_external(external_id)
        client = self._client("bedrock-agentcore-control")
        version = self._latest_version(client, harness_id)
        try:
            ep = self._default_endpoint(client, harness_id)
            if ep:
                client.update_harness_endpoint(
                    harnessId=harness_id,
                    endpointName=self._endpoint_name,
                    targetVersion=version,
                    description="KEEL resume",
                )
                action = "endpoint_updated"
            else:
                client.create_harness_endpoint(
                    harnessId=harness_id,
                    endpointName=self._endpoint_name,
                    targetVersion=version,
                    description="KEEL resume",
                )
                action = "endpoint_created"
            return {
                "provider": "bedrock_agentcore",
                "operation": "resume",
                "harness_id": harness_id,
                "endpoint": self._endpoint_name,
                "version": version,
                "action": action,
            }
        except Exception as exc:  # noqa: BLE001
            raise RuntimeError(f"AgentCore resume failed: {exc}") from exc

    async def restart(self, external_id: str) -> dict[str, Any]:
        sus = await self.suspend(external_id)
        time.sleep(1)
        res = await self.resume(external_id)
        return {
            "provider": "bedrock_agentcore",
            "operation": "restart",
            "harness_id": self._harness_id_from_external(external_id),
            "suspend": sus,
            "resume": res,
        }

    async def delete_from_source(self, external_id: str) -> dict[str, Any]:
        await self.authenticate()
        harness_id = self._harness_id_from_external(external_id)
        client = self._client("bedrock-agentcore-control")
        try:
            client.delete_harness(harnessId=harness_id, deleteManagedMemory=True)
            return {
                "provider": "bedrock_agentcore",
                "operation": "delete_from_source",
                "harness_id": harness_id,
                "deleted": True,
            }
        except Exception as exc:  # noqa: BLE001
            raise RuntimeError(f"AgentCore DeleteHarness failed: {exc}") from exc

    async def get_telemetry(self, external_id: str) -> dict[str, Any]:
        """Best-effort CloudWatch metrics; KEEL invoke rollups fill Activity when empty."""
        await self.authenticate()
        hid = self._harness_id_from_external(external_id)
        try:
            import boto3  # type: ignore
            from datetime import datetime, timedelta, timezone
        except ImportError as exc:
            raise RuntimeError("boto3 required for AgentCore telemetry") from exc

        cw = boto3.client("cloudwatch", region_name=self.region)
        end = datetime.now(timezone.utc)
        start = end - timedelta(days=30)
        notes: list[str] = []
        sessions = exceptions = runtime_seconds = 0.0

        for namespace, metric, dims in (
            (
                "AWS/BedrockAgentCore",
                "Invocations",
                [{"Name": "HarnessId", "Value": hid}],
            ),
            (
                "AWS/Bedrock-AgentCore",
                "Invocations",
                [{"Name": "HarnessId", "Value": hid}],
            ),
        ):
            try:
                resp = cw.get_metric_statistics(
                    Namespace=namespace,
                    MetricName=metric,
                    Dimensions=dims,
                    StartTime=start,
                    EndTime=end,
                    Period=86400,
                    Statistics=["Sum"],
                )
                for dp in resp.get("Datapoints") or []:
                    sessions += float(dp.get("Sum") or 0)
                if resp.get("Datapoints"):
                    break
            except Exception as exc:  # noqa: BLE001
                notes.append(f"{namespace}/{metric}: {exc}")

        return {
            "sessions": int(sessions),
            "exceptions": int(exceptions),
            "runtime_seconds": float(runtime_seconds),
            "unique_users": 0,
            "tool_calls": 0,
            "invocations": int(sessions),
            "daily": [],
            "provider": "bedrock_agentcore",
            "notes": notes,
            "available": sessions > 0,
        }

    async def inspect_tools(self, external_id: str) -> list[dict[str, Any]]:
        raise UnsupportedOperationError("inspect_tools", self.connector_type)
