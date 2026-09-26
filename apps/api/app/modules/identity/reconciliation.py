"""Single-purpose leased session revocation; network effects occur outside database locks."""

from uuid import UUID, uuid4

import httpx
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url


class SessionRevoker:
    def __init__(
        self,
        database_url: str,
        issuer: str,
        client_id: str,
        secret: str,
        client: httpx.Client | None = None,
    ):
        if make_url(database_url).username != "dlrbvp_worker":
            raise ValueError("Session revocation requires the separate worker role")
        self.engine = create_engine(
            database_url,
            hide_parameters=True,
            pool_pre_ping=True,
            connect_args={"connect_timeout": 5},
        )
        self.issuer, self.client_id, self.secret = issuer, client_id, secret
        self.client = client or httpx.Client(timeout=5, follow_redirects=False, trust_env=False)
        self.worker = uuid4()

    def close(self):
        self.client.close()
        self.engine.dispose()

    def run_once(self) -> str:
        with self.engine.begin() as connection:
            job = connection.execute(
                text("SELECT iam.identity_claim_revocation(:worker)"), {"worker": self.worker}
            ).scalar_one()
        if job is None:
            return "IDLE"
        outcome = "RETRY_REQUIRED"
        try:
            if job["issuer"] != self.issuer or str(UUID(job["subject"])) != job["subject"]:
                outcome = "RECONCILIATION_REQUIRED"
            else:
                response = self.client.post(
                    self.issuer + "/protocol/openid-connect/token",
                    auth=(self.client_id, self.secret),
                    data={"grant_type": "client_credentials"},
                )
                response.raise_for_status()
                token = response.json()["access_token"]
                endpoint = self.issuer.replace("/realms/", "/admin/realms/", 1)
                response = self.client.post(
                    endpoint + "/users/" + job["subject"] + "/logout",
                    headers={"Authorization": "Bearer " + token},
                )
                if response.status_code == 404:
                    outcome = "RECONCILIATION_REQUIRED"
                else:
                    response.raise_for_status()
                    outcome = "SUCCEEDED"
        except httpx.HTTPError, ValueError, KeyError, TypeError:
            outcome = "RETRY_REQUIRED"
        with self.engine.begin() as connection:
            accepted = connection.execute(
                text("SELECT iam.identity_finish_revocation(:job,:generation,:worker,:outcome)"),
                dict(
                    job=UUID(job["jobId"]),
                    generation=int(job["generation"]),
                    worker=self.worker,
                    outcome=outcome,
                ),
            ).scalar_one()
        return outcome if accepted else "LEASE_LOST"
