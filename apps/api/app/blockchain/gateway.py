"""The single boundary between SL-DLRBVP and Hyperledger Fabric (PR1-M7).

`BlockchainGateway` is the only interface the services use. The production
implementation, `FabricAdapterGateway`, calls the internal Node adapter
(ADR-0015), which is the only process holding a Fabric identity. Nothing here
fabricates a ledger response: every result comes from a real peer, and every
failure is reported as a classified `GatewayError`.

Classification vocabulary (shared with blockchain/gateway/src/classify.ts):
``submitted`` says whether the transaction may have reached the orderer.
``NO`` -> safe to submit again; ``UNKNOWN`` -> reconcile against the ledger
before any resubmission; ``YES`` -> it was ordered.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Literal, Protocol

import httpx

from app.core.config import Settings
from app.core.logging import get_logger

logger = get_logger(__name__)

Submitted = Literal["NO", "UNKNOWN", "YES"]

#: Classifications the backend may record. Kept in step with the adapter.
CLASSIFICATIONS = frozenset(
    {
        "NETWORK_UNAVAILABLE",
        "PEER_UNAVAILABLE",
        "ORDERER_UNAVAILABLE",
        "CHAINCODE_UNAVAILABLE",
        "ENDORSEMENT_FAILURE",
        "INVALID_PROPOSAL",
        "AUTHORIZATION_FAILURE",
        "CHAINCODE_VALIDATION",
        "ANCHOR_CONFLICT",
        "TIMEOUT_NOT_SUBMITTED",
        "UNKNOWN_OUTCOME",
        "MVCC_CONFLICT",
        "COMMIT_INVALID",
        "INTERNAL_ERROR",
        "LEDGER_DISABLED",
        "ADAPTER_UNAUTHORIZED",
        "RETRY_EXHAUSTED",
        "SNAPSHOT_INVALID",
    }
)

MAX_DETAIL = 500


class GatewayError(Exception):
    """A classified ledger failure. `detail` is admin-only diagnostic text."""

    def __init__(
        self,
        classification: str,
        *,
        retryable: bool,
        submitted: Submitted,
        detail: str = "",
        transaction_id: str | None = None,
        chaincode_code: str | None = None,
    ) -> None:
        self.classification = (
            classification if classification in CLASSIFICATIONS else "INTERNAL_ERROR"
        )
        self.retryable = retryable
        self.submitted: Submitted = submitted
        self.detail = detail[:MAX_DETAIL]
        self.transaction_id = transaction_id
        self.chaincode_code = chaincode_code
        super().__init__(f"{self.classification}: {self.detail}")


@dataclass(frozen=True, slots=True)
class LedgerAnchor:
    """An anchor record as stored on the ledger."""

    anchor_id: str
    parcel_id: str
    parcel_ref: str
    registration_ref: str
    ownership_state_ref: str
    payload_hash: str
    geometry_hash: str
    ownership_state_hash: str
    registered_at: str
    anchor_schema: str
    event_type: str
    tx_id: str
    tx_timestamp: str
    submitter_msp_id: str
    raw: dict[str, Any]

    @classmethod
    def from_record(cls, record: dict[str, Any]) -> LedgerAnchor:
        try:
            return cls(
                anchor_id=record["anchorId"],
                parcel_id=record["parcelId"],
                parcel_ref=record["parcelRef"],
                registration_ref=record["registrationRef"],
                ownership_state_ref=record["ownershipStateRef"],
                payload_hash=record["payloadHash"],
                geometry_hash=record["geometryHash"],
                ownership_state_hash=record["ownershipStateHash"],
                registered_at=record["registeredAt"],
                anchor_schema=record["anchorSchema"],
                event_type=record["eventType"],
                tx_id=record["txId"],
                tx_timestamp=record["txTimestamp"],
                submitter_msp_id=record["submitterMspId"],
                raw=record,
            )
        except (KeyError, TypeError) as exc:
            raise GatewayError(
                "INTERNAL_ERROR",
                retryable=True,
                submitted="NO",
                detail="ledger returned an anchor record of unexpected shape",
            ) from exc

    def ledger_input(self) -> dict[str, str]:
        """The caller-supplied fields of the record, for exact comparison."""
        from app.blockchain.canonical import LEDGER_INPUT_FIELDS

        return {field: str(self.raw.get(field)) for field in LEDGER_INPUT_FIELDS}


@dataclass(frozen=True, slots=True)
class SubmitResult:
    """A committed, VALID transaction, as reported by the peer's commit status."""

    transaction_id: str
    block_number: int | None
    validation_code: str
    outcome: Literal["ANCHORED", "ALREADY_ANCHORED"]
    anchor: LedgerAnchor


@dataclass(frozen=True, slots=True)
class TransactionLookup:
    transaction_id: str
    found: bool
    valid: bool | None
    validation_code: str | None
    block_number: int | None


@dataclass(frozen=True, slots=True)
class LedgerHealth:
    ok: bool
    detail: str
    contract_version: str | None = None


def _record_fields(record: dict[str, Any], fields: tuple[str, ...]) -> dict[str, str]:
    return {field: str(record.get(field)) for field in fields}


@dataclass(frozen=True, slots=True)
class LedgerCertificateRecord:
    """A certificate issuance or revocation record as stored on the ledger (M8)."""

    tx_id: str
    tx_timestamp: str
    submitter_msp_id: str
    raw: dict[str, Any]

    @classmethod
    def from_record(cls, record: Any) -> LedgerCertificateRecord:
        if not isinstance(record, dict):
            raise GatewayError(
                "INTERNAL_ERROR",
                retryable=True,
                submitted="NO",
                detail="ledger returned a certificate record of unexpected shape",
            )
        try:
            return cls(
                tx_id=str(record["txId"]),
                tx_timestamp=str(record["txTimestamp"]),
                submitter_msp_id=str(record["submitterMspId"]),
                raw=record,
            )
        except KeyError as exc:
            raise GatewayError(
                "INTERNAL_ERROR",
                retryable=True,
                submitted="NO",
                detail="ledger returned a certificate record of unexpected shape",
            ) from exc

    def input_fields(self, fields: tuple[str, ...]) -> dict[str, str]:
        """The caller-supplied fields of the record, for exact comparison."""
        return _record_fields(self.raw, fields)


@dataclass(frozen=True, slots=True)
class LedgerCertificate:
    """`GetCertificate`: the issuance record and, if any, the revocation record.

    From landregistry 1.2.0 (PR1-M9) the ledger also reports the transfer that
    superseded the certificate (``supersession``), written by
    ``AnchorOwnershipTransfer``; earlier records simply have none.
    """

    certificate_key: str
    issuance: LedgerCertificateRecord
    revocation: LedgerCertificateRecord | None
    supersession: dict[str, Any] | None = None

    @property
    def revoked(self) -> bool:
        return self.revocation is not None

    @property
    def superseded_by_transfer_key(self) -> str | None:
        if not self.supersession:
            return None
        value = self.supersession.get("transferKey")
        return str(value) if value else None


@dataclass(frozen=True, slots=True)
class LedgerTransfer:
    """An ownership-transfer record as stored on the ledger (landregistry 1.2.0, PR1-M9)."""

    transfer_key: str
    tx_id: str
    tx_timestamp: str
    submitter_msp_id: str
    raw: dict[str, Any]

    @classmethod
    def from_record(cls, record: Any) -> LedgerTransfer:
        if not isinstance(record, dict):
            raise GatewayError(
                "INTERNAL_ERROR",
                retryable=True,
                submitted="NO",
                detail="ledger returned a transfer record of unexpected shape",
            )
        try:
            return cls(
                transfer_key=str(record["transferKey"]),
                tx_id=str(record["txId"]),
                tx_timestamp=str(record["txTimestamp"]),
                submitter_msp_id=str(record["submitterMspId"]),
                raw=record,
            )
        except KeyError as exc:
            raise GatewayError(
                "INTERNAL_ERROR",
                retryable=True,
                submitted="NO",
                detail="ledger returned a transfer record of unexpected shape",
            ) from exc

    def input_fields(self, fields: tuple[str, ...]) -> dict[str, str]:
        return _record_fields(self.raw, fields)


@dataclass(frozen=True, slots=True)
class TransferSubmitResult:
    """A committed, VALID AnchorOwnershipTransfer transaction."""

    transaction_id: str
    block_number: int | None
    validation_code: str
    #: ANCHORED | ALREADY_ANCHORED
    outcome: str
    record: LedgerTransfer


@dataclass(frozen=True, slots=True)
class CertificateSubmitResult:
    """A committed, VALID IssueCertificate / RevokeCertificate transaction."""

    transaction_id: str
    block_number: int | None
    validation_code: str
    #: ISSUED | ALREADY_ISSUED | REVOKED | ALREADY_REVOKED
    outcome: str
    #: The record this call concerns (issuance for Issue, revocation for Revoke).
    record: LedgerCertificateRecord


CERTIFICATE_SUBMIT_OUTCOMES = {
    "IssueCertificate": ("ISSUED", "ALREADY_ISSUED", "certificate"),
    "RevokeCertificate": ("REVOKED", "ALREADY_REVOKED", "revocation"),
}


class BlockchainGateway(Protocol):
    """Everything the backend may ask of the ledger."""

    @property
    def channel(self) -> str: ...

    @property
    def chaincode(self) -> str: ...

    async def health(self) -> LedgerHealth: ...

    async def get_anchor(self, anchor_id: str) -> LedgerAnchor | None: ...

    async def submit_anchor(self, ledger_input_json: str) -> SubmitResult: ...

    async def lookup_transaction(self, transaction_id: str) -> TransactionLookup: ...

    async def parcel_history(self, parcel_id: str) -> list[dict[str, Any]]: ...

    async def list_anchors(
        self, page_size: int, bookmark: str = ""
    ) -> tuple[list[LedgerAnchor], str]: ...

    # -- PR1-M8 certificates -------------------------------------------------
    async def get_certificate(self, certificate_key: str) -> LedgerCertificate | None: ...

    async def submit_certificate(
        self, function: str, ledger_input_json: str
    ) -> CertificateSubmitResult: ...

    async def certificate_history(self, certificate_key: str) -> list[dict[str, Any]]: ...

    async def list_certificates(
        self, page_size: int, bookmark: str = ""
    ) -> tuple[list[dict[str, Any]], str]: ...

    # -- PR1-M9 ownership transfers -------------------------------------------
    async def get_transfer(self, transfer_key: str) -> LedgerTransfer | None: ...

    async def submit_transfer(self, ledger_input_json: str) -> TransferSubmitResult: ...

    async def ownership_chain(self, parcel_id: str) -> dict[str, Any]: ...


def _to_int(value: Any) -> int | None:
    try:
        return int(value) if value not in (None, "") else None
    except (TypeError, ValueError):
        return None


class DisabledGateway:
    """Used when FABRIC_ENABLED is false. Honest: the ledger is unavailable."""

    def __init__(self, settings: Settings) -> None:
        self._channel = settings.fabric_channel
        self._chaincode = settings.fabric_chaincode

    @property
    def channel(self) -> str:
        return self._channel

    @property
    def chaincode(self) -> str:
        return self._chaincode

    def _error(self) -> GatewayError:
        return GatewayError(
            "LEDGER_DISABLED",
            retryable=True,
            submitted="NO",
            detail="FABRIC_ENABLED is false; no ledger is configured.",
        )

    async def health(self) -> LedgerHealth:
        return LedgerHealth(ok=False, detail="Fabric is disabled (FABRIC_ENABLED=false).")

    async def get_anchor(self, anchor_id: str) -> LedgerAnchor | None:
        raise self._error()

    async def submit_anchor(self, ledger_input_json: str) -> SubmitResult:
        raise self._error()

    async def lookup_transaction(self, transaction_id: str) -> TransactionLookup:
        raise self._error()

    async def parcel_history(self, parcel_id: str) -> list[dict[str, Any]]:
        raise self._error()

    async def list_anchors(
        self, page_size: int, bookmark: str = ""
    ) -> tuple[list[LedgerAnchor], str]:
        raise self._error()

    async def get_certificate(self, certificate_key: str) -> LedgerCertificate | None:
        raise self._error()

    async def submit_certificate(
        self, function: str, ledger_input_json: str
    ) -> CertificateSubmitResult:
        raise self._error()

    async def certificate_history(self, certificate_key: str) -> list[dict[str, Any]]:
        raise self._error()

    async def list_certificates(
        self, page_size: int, bookmark: str = ""
    ) -> tuple[list[dict[str, Any]], str]:
        raise self._error()

    async def get_transfer(self, transfer_key: str) -> LedgerTransfer | None:
        raise self._error()

    async def submit_transfer(self, ledger_input_json: str) -> TransferSubmitResult:
        raise self._error()

    async def ownership_chain(self, parcel_id: str) -> dict[str, Any]:
        raise self._error()


class FabricAdapterGateway:
    """HTTP client for the internal Fabric Gateway adapter (ADR-0015)."""

    #: Must exceed the adapter's own endorse + submit + commit-status deadlines
    #: (20 + 10 + 60 s) so the adapter, not this client, reports the phase.
    SUBMIT_TIMEOUT_SECONDS = 100.0
    EVALUATE_TIMEOUT_SECONDS = 20.0

    def __init__(self, settings: Settings, client: httpx.AsyncClient | None = None) -> None:
        token = settings.fabric_adapter_token.get_secret_value()
        self._channel = settings.fabric_channel
        self._chaincode = settings.fabric_chaincode
        self._client = client or httpx.AsyncClient(
            base_url=settings.fabric_adapter_url.rstrip("/"),
            headers={"Authorization": f"Bearer {token}"},
            timeout=httpx.Timeout(self.EVALUATE_TIMEOUT_SECONDS, connect=5.0),
        )

    @property
    def channel(self) -> str:
        return self._channel

    @property
    def chaincode(self) -> str:
        return self._chaincode

    async def aclose(self) -> None:
        await self._client.aclose()

    # -- transport --------------------------------------------------------
    @staticmethod
    def _from_response(response: httpx.Response) -> GatewayError:
        try:
            error = response.json().get("error") or {}
        except (ValueError, AttributeError):
            error = {}
        if response.status_code == 401:
            return GatewayError(
                "ADAPTER_UNAUTHORIZED",
                retryable=False,
                submitted="NO",
                detail="the adapter rejected the API's token (check FABRIC_ADAPTER_TOKEN)",
            )
        submitted = error.get("submitted")
        return GatewayError(
            str(error.get("classification") or "INTERNAL_ERROR"),
            retryable=bool(error.get("retryable", True)),
            submitted=submitted if submitted in ("NO", "UNKNOWN", "YES") else "UNKNOWN",
            detail=str(error.get("detail") or f"adapter HTTP {response.status_code}"),
            transaction_id=error.get("transactionId"),
            chaincode_code=error.get("chaincodeCode"),
        )

    async def _request(
        self,
        method: str,
        path: str,
        *,
        body: dict[str, Any] | None = None,
        deadline_seconds: float | None = None,
        is_submit: bool = False,
    ) -> dict[str, Any]:
        try:
            response = await self._client.request(
                method,
                path,
                json=body,
                timeout=deadline_seconds or self.EVALUATE_TIMEOUT_SECONDS,
            )
        except httpx.ConnectError as exc:
            # The request never reached the adapter: nothing was submitted.
            raise GatewayError(
                "NETWORK_UNAVAILABLE",
                retryable=True,
                submitted="NO",
                detail=f"adapter unreachable ({type(exc).__name__})",
            ) from exc
        except httpx.TimeoutException as exc:
            # For a submit, a lost response does NOT mean the transaction failed.
            raise GatewayError(
                "UNKNOWN_OUTCOME" if is_submit else "TIMEOUT_NOT_SUBMITTED",
                retryable=True,
                submitted="UNKNOWN" if is_submit else "NO",
                detail=f"no response from the adapter ({type(exc).__name__})",
            ) from exc
        except httpx.HTTPError as exc:
            raise GatewayError(
                "UNKNOWN_OUTCOME" if is_submit else "NETWORK_UNAVAILABLE",
                retryable=True,
                submitted="UNKNOWN" if is_submit else "NO",
                detail=f"adapter transport error ({type(exc).__name__})",
            ) from exc
        if response.status_code != 200:
            raise self._from_response(response)
        try:
            data = response.json()
        except ValueError as exc:
            raise GatewayError(
                "UNKNOWN_OUTCOME" if is_submit else "INTERNAL_ERROR",
                retryable=True,
                submitted="UNKNOWN" if is_submit else "NO",
                detail="adapter returned a non-JSON body",
            ) from exc
        if not isinstance(data, dict):
            raise GatewayError(
                "INTERNAL_ERROR", retryable=True, submitted="NO", detail="unexpected body"
            )
        return data

    async def _evaluate(self, function: str, *args: str) -> dict[str, Any]:
        data = await self._request(
            "POST", "/v1/evaluate", body={"function": function, "args": list(args)}
        )
        try:
            result = json.loads(data["result"])
        except (KeyError, TypeError, ValueError) as exc:
            raise GatewayError(
                "INTERNAL_ERROR",
                retryable=True,
                submitted="NO",
                detail=f"{function} returned an unexpected result",
            ) from exc
        if not isinstance(result, dict):
            raise GatewayError(
                "INTERNAL_ERROR", retryable=True, submitted="NO", detail="unexpected result"
            )
        return result

    # -- BlockchainGateway ----------------------------------------------------
    async def health(self) -> LedgerHealth:
        try:
            data = await self._request("GET", "/v1/health")
        except GatewayError as exc:
            return LedgerHealth(ok=False, detail=f"{exc.classification}")
        contract = data.get("contract") or {}
        return LedgerHealth(
            ok=bool(data.get("ok")),
            detail=f"channel {data.get('channel')}, chaincode {data.get('chaincode')}",
            contract_version=contract.get("version"),
        )

    async def get_anchor(self, anchor_id: str) -> LedgerAnchor | None:
        result = await self._evaluate("GetRegistrationAnchor", anchor_id)
        if not result.get("found"):
            return None
        return LedgerAnchor.from_record(result["anchor"])

    async def submit_anchor(self, ledger_input_json: str) -> SubmitResult:
        data = await self._request(
            "POST",
            "/v1/submit",
            body={"function": "AnchorRegistration", "args": [ledger_input_json]},
            deadline_seconds=self.SUBMIT_TIMEOUT_SECONDS,
            is_submit=True,
        )
        tx_id = str(data.get("transactionId") or "")
        try:
            result = json.loads(data["result"])
            outcome = result["status"]
            anchor = LedgerAnchor.from_record(result["anchor"])
        except (KeyError, TypeError, ValueError) as exc:
            # Committed VALID but unreadable result: reconcile, never guess.
            raise GatewayError(
                "UNKNOWN_OUTCOME",
                retryable=True,
                submitted="YES",
                detail="committed transaction returned an unreadable result",
                transaction_id=tx_id or None,
            ) from exc
        if outcome not in ("ANCHORED", "ALREADY_ANCHORED"):
            raise GatewayError(
                "UNKNOWN_OUTCOME",
                retryable=True,
                submitted="YES",
                detail=f"unexpected chaincode status {outcome!r}",
                transaction_id=tx_id or None,
            )
        return SubmitResult(
            transaction_id=tx_id,
            block_number=_to_int(data.get("blockNumber")),
            validation_code=str(data.get("validationCode") or ""),
            outcome=outcome,
            anchor=anchor,
        )

    async def lookup_transaction(self, transaction_id: str) -> TransactionLookup:
        data = await self._request("GET", f"/v1/transactions/{transaction_id}")
        return TransactionLookup(
            transaction_id=transaction_id,
            found=bool(data.get("found")),
            valid=data.get("valid"),
            validation_code=data.get("validationCode"),
            block_number=_to_int(data.get("blockNumber")),
        )

    async def parcel_history(self, parcel_id: str) -> list[dict[str, Any]]:
        result = await self._evaluate("GetParcelHistory", parcel_id)
        events = result.get("events")
        return events if isinstance(events, list) else []

    async def list_anchors(
        self, page_size: int, bookmark: str = ""
    ) -> tuple[list[LedgerAnchor], str]:
        result = await self._evaluate("ListAnchors", str(page_size), bookmark)
        anchors = [LedgerAnchor.from_record(a) for a in result.get("anchors") or []]
        return anchors, str(result.get("bookmark") or "")

    # -- PR1-M8 certificates -------------------------------------------------
    async def get_certificate(self, certificate_key: str) -> LedgerCertificate | None:
        result = await self._evaluate("GetCertificate", certificate_key)
        if not result.get("found"):
            return None
        revocation = result.get("revocation")
        supersession = result.get("supersession")
        return LedgerCertificate(
            certificate_key=certificate_key,
            issuance=LedgerCertificateRecord.from_record(result.get("certificate")),
            revocation=(
                LedgerCertificateRecord.from_record(revocation) if revocation is not None else None
            ),
            supersession=supersession if isinstance(supersession, dict) else None,
        )

    async def submit_certificate(
        self, function: str, ledger_input_json: str
    ) -> CertificateSubmitResult:
        if function not in CERTIFICATE_SUBMIT_OUTCOMES:
            raise ValueError(f"not a certificate function: {function}")
        fresh, replay, record_field = CERTIFICATE_SUBMIT_OUTCOMES[function]
        data = await self._request(
            "POST",
            "/v1/submit",
            body={"function": function, "args": [ledger_input_json]},
            deadline_seconds=self.SUBMIT_TIMEOUT_SECONDS,
            is_submit=True,
        )
        tx_id = str(data.get("transactionId") or "")
        try:
            result = json.loads(data["result"])
            outcome = str(result["status"])
            record = LedgerCertificateRecord.from_record(result[record_field])
        except (KeyError, TypeError, ValueError, GatewayError) as exc:
            # Committed VALID but unreadable result: reconcile, never guess.
            raise GatewayError(
                "UNKNOWN_OUTCOME",
                retryable=True,
                submitted="YES",
                detail="committed transaction returned an unreadable result",
                transaction_id=tx_id or None,
            ) from exc
        if outcome not in (fresh, replay):
            raise GatewayError(
                "UNKNOWN_OUTCOME",
                retryable=True,
                submitted="YES",
                detail=f"unexpected chaincode status {outcome!r}",
                transaction_id=tx_id or None,
            )
        return CertificateSubmitResult(
            transaction_id=tx_id,
            block_number=_to_int(data.get("blockNumber")),
            validation_code=str(data.get("validationCode") or ""),
            outcome=outcome,
            record=record,
        )

    async def certificate_history(self, certificate_key: str) -> list[dict[str, Any]]:
        result = await self._evaluate("GetCertificateHistory", certificate_key)
        events = result.get("events")
        return events if isinstance(events, list) else []

    async def list_certificates(
        self, page_size: int, bookmark: str = ""
    ) -> tuple[list[dict[str, Any]], str]:
        result = await self._evaluate("ListCertificates", str(page_size), bookmark)
        records = [r for r in result.get("certificates") or [] if isinstance(r, dict)]
        return records, str(result.get("bookmark") or "")

    # -- PR1-M9 ownership transfers -------------------------------------------
    async def get_transfer(self, transfer_key: str) -> LedgerTransfer | None:
        result = await self._evaluate("GetOwnershipTransfer", transfer_key)
        if not result.get("found"):
            return None
        return LedgerTransfer.from_record(result.get("transfer"))

    async def submit_transfer(self, ledger_input_json: str) -> TransferSubmitResult:
        data = await self._request(
            "POST",
            "/v1/submit",
            body={"function": "AnchorOwnershipTransfer", "args": [ledger_input_json]},
            deadline_seconds=self.SUBMIT_TIMEOUT_SECONDS,
            is_submit=True,
        )
        tx_id = str(data.get("transactionId") or "")
        try:
            result = json.loads(data["result"])
            outcome = str(result["status"])
            record = LedgerTransfer.from_record(result["transfer"])
        except (KeyError, TypeError, ValueError, GatewayError) as exc:
            # Committed VALID but unreadable result: reconcile, never guess.
            raise GatewayError(
                "UNKNOWN_OUTCOME",
                retryable=True,
                submitted="YES",
                detail="committed transaction returned an unreadable result",
                transaction_id=tx_id or None,
            ) from exc
        if outcome not in ("ANCHORED", "ALREADY_ANCHORED"):
            raise GatewayError(
                "UNKNOWN_OUTCOME",
                retryable=True,
                submitted="YES",
                detail=f"unexpected chaincode status {outcome!r}",
                transaction_id=tx_id or None,
            )
        return TransferSubmitResult(
            transaction_id=tx_id,
            block_number=_to_int(data.get("blockNumber")),
            validation_code=str(data.get("validationCode") or ""),
            outcome=outcome,
            record=record,
        )

    async def ownership_chain(self, parcel_id: str) -> dict[str, Any]:
        return await self._evaluate("GetParcelOwnershipChain", parcel_id)


_gateway: BlockchainGateway | None = None


def get_gateway(settings: Settings) -> BlockchainGateway:
    """Process-wide gateway. Tests replace it with `set_gateway`."""
    global _gateway
    if _gateway is None:
        _gateway = (
            FabricAdapterGateway(settings) if settings.fabric_enabled else DisabledGateway(settings)
        )
    return _gateway


def set_gateway(gateway: BlockchainGateway | None) -> None:
    global _gateway
    _gateway = gateway
