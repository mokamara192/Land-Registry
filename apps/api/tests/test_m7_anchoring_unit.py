"""PR1-M7 unit tests: adapter client error mapping, backoff, labels, settings.

The adapter's HTTP responses are produced by httpx.MockTransport here, so the
client's interpretation of each documented response shape is pinned. The real
adapter and ledger are exercised by tests/integration/test_m7_fabric_ledger.py.
"""

from __future__ import annotations

import json

import httpx
import pytest
from app.blockchain.gateway import DisabledGateway, FabricAdapterGateway, GatewayError
from app.core.config import Settings
from app.services.anchoring import backoff_seconds, citizen_ledger_label
from pydantic import ValidationError

TOKEN = "t" * 32


def _settings(**override: object) -> Settings:
    values: dict[str, object] = {
        "fabric_enabled": True,
        "fabric_adapter_token": TOKEN,
        "fabric_adapter_url": "http://adapter.test",
    }
    values.update(override)
    return Settings(**values)  # type: ignore[arg-type]


def _gateway(handler) -> FabricAdapterGateway:  # type: ignore[no-untyped-def]
    client = httpx.AsyncClient(
        base_url="http://adapter.test",
        headers={"Authorization": f"Bearer {TOKEN}"},
        transport=httpx.MockTransport(handler),
    )
    return FabricAdapterGateway(_settings(), client=client)


RECORD = {
    "anchorSchema": "sl-dlrbvp/registration-anchor/v1",
    "anchorId": "reg:v1:22222222-2222-4222-8222-222222222222",
    "eventType": "INITIAL_REGISTRATION",
    "parcelId": "11111111-1111-4111-8111-111111111111",
    "parcelRef": "SL-WAU-000123",
    "registrationRef": "22222222-2222-4222-8222-222222222222",
    "ownershipStateRef": "osr:v1:22222222-2222-4222-8222-222222222222",
    "payloadHash": "a" * 64,
    "geometryHash": "b" * 64,
    "ownershipStateHash": "c" * 64,
    "registeredAt": "2026-10-24T08:30:15.123456Z",
    "docType": "registrationAnchor",
    "txId": "d" * 64,
    "txTimestamp": "2026-10-24T08:30:16.000Z",
    "submitterMspId": "NLAMSP",
}


class TestAdapterClient:
    async def test_submit_success_is_parsed_from_the_commit_status(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            assert request.headers["authorization"] == f"Bearer {TOKEN}"
            body = json.loads(request.content)
            assert body["function"] == "AnchorRegistration"
            return httpx.Response(
                200,
                json={
                    "transactionId": "d" * 64,
                    "validationCode": "VALID",
                    "blockNumber": "7",
                    "result": json.dumps({"status": "ANCHORED", "anchor": RECORD}),
                },
            )

        result = await _gateway(handler).submit_anchor("{}")
        assert result.outcome == "ANCHORED"
        assert result.block_number == 7
        assert result.anchor.tx_id == "d" * 64

    async def test_classified_adapter_error_is_preserved(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(
                503,
                json={
                    "error": {
                        "classification": "ORDERER_UNAVAILABLE",
                        "retryable": True,
                        "submitted": "UNKNOWN",
                        "transactionId": "e" * 64,
                        "detail": "orderer down",
                    }
                },
            )

        with pytest.raises(GatewayError) as caught:
            await _gateway(handler).submit_anchor("{}")
        assert caught.value.classification == "ORDERER_UNAVAILABLE"
        assert caught.value.submitted == "UNKNOWN"
        assert caught.value.transaction_id == "e" * 64

    async def test_submit_timeout_is_unknown_outcome_never_failure(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            raise httpx.ReadTimeout("lost", request=request)

        with pytest.raises(GatewayError) as caught:
            await _gateway(handler).submit_anchor("{}")
        assert caught.value.classification == "UNKNOWN_OUTCOME"
        assert caught.value.submitted == "UNKNOWN" and caught.value.retryable

    async def test_unreachable_adapter_means_nothing_was_submitted(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            raise httpx.ConnectError("refused", request=request)

        with pytest.raises(GatewayError) as caught:
            await _gateway(handler).submit_anchor("{}")
        assert caught.value.classification == "NETWORK_UNAVAILABLE"
        assert caught.value.submitted == "NO"

    async def test_wrong_token_is_not_retryable(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(401, json={"error": {"classification": "ADAPTER_UNAUTHORIZED"}})

        with pytest.raises(GatewayError) as caught:
            await _gateway(handler).get_anchor(RECORD["anchorId"])
        assert caught.value.classification == "ADAPTER_UNAUTHORIZED"
        assert not caught.value.retryable

    async def test_get_anchor_found_and_not_found(self) -> None:
        responses = iter(
            [
                {"found": True, "anchor": RECORD},
                {"found": False, "anchorId": RECORD["anchorId"]},
            ]
        )

        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(200, json={"result": json.dumps(next(responses))})

        gateway = _gateway(handler)
        found = await gateway.get_anchor(RECORD["anchorId"])
        assert found is not None and found.payload_hash == "a" * 64
        assert await gateway.get_anchor(RECORD["anchorId"]) is None

    async def test_unknown_classification_degrades_to_internal_error(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(500, json={"error": {"classification": "SOMETHING_NEW"}})

        with pytest.raises(GatewayError) as caught:
            await _gateway(handler).get_anchor(RECORD["anchorId"])
        assert caught.value.classification == "INTERNAL_ERROR"

    async def test_disabled_gateway_reports_unavailable_and_never_fabricates(self) -> None:
        gateway = DisabledGateway(_settings(fabric_enabled=False, fabric_adapter_token=""))
        assert not (await gateway.health()).ok
        with pytest.raises(GatewayError) as caught:
            await gateway.submit_anchor("{}")
        assert caught.value.classification == "LEDGER_DISABLED"


class TestPolicy:
    def test_backoff_is_exponential_and_capped(self) -> None:
        s = _settings(anchor_retry_base_seconds=5, anchor_retry_cap_seconds=300)
        assert [backoff_seconds(s, n) for n in (1, 2, 3, 4, 5, 6, 7, 20)] == [
            5,
            10,
            20,
            40,
            80,
            160,
            300,
            300,
        ]

    def test_enabled_ledger_requires_a_strong_adapter_token(self) -> None:
        with pytest.raises(ValidationError):
            _settings(fabric_adapter_token="short")

    def test_citizen_label_has_no_ledger_jargon(self) -> None:
        for status in (
            "NOT_ANCHORED",
            "PENDING",
            "SUBMITTED",
            "ANCHORED",
            "FAILED_RETRYABLE",
            "FAILED_PERMANENT",
        ):
            label = citizen_ledger_label(status).lower()
            for jargon in ("fabric", "blockchain", "hash", "chaincode", "failed_", "tx"):
                assert jargon not in label, (status, label)
