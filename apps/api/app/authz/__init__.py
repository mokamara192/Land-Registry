"""PR2-M1 authorization: effective permissions, jurisdiction scopes and guards (ADR-0018/0019).

    User -> Role -> Permissions -> Organization -> Jurisdiction -> Resource/Case

* `context` - the immutable per-request authorization context and scope coverage.
* `loader` - builds the context from PostgreSQL for a verified token.
* `resolver` - resolves a resource's jurisdiction (district, community, area).
* `guards` - FastAPI guards that check permission and jurisdiction and audit denials.

Nothing here trusts a client value: roles come from the verified token, everything
else from the database.
"""
