"""Hyperledger Fabric anchoring support (PR1-M7, ADR-0003, ADR-0015).

PostgreSQL/PostGIS remains the system of record. This package builds the
deterministic, hash-only anchor payload and talks to the ledger through one
boundary (`gateway.BlockchainGateway`). PROTOTYPE: anchoring is integrity
evidence for synthetic records, not legal registration.
"""
