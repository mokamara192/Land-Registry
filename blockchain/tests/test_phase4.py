"""Offline checks: configuration, bootstrap safeguards and frozen proof fixtures.

These tests do not execute Fabric, CA enrollment, chaincode or legal workflows.
"""
import copy
import graphlib
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import tarfile
import tempfile
import unittest
from unittest.mock import patch

BLOCKCHAIN = Path(__file__).resolve().parents[1]
DEV = BLOCKCHAIN / "network" / "dev"


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


dev = module("dev", DEV / "dev.py")
container = module("container", DEV / "scripts" / "container.py")
fetch_tools = module("fetch_tools", DEV / "scripts" / "fetch_tools.py")


class NetworkConfiguration(unittest.TestCase):
    def setUp(self):
        self.compose = read(DEV / "compose.yaml")
        self.profile = read(DEV / "configtx.yaml")["Profiles"]["RegistryProofDev"]

    def test_ports_and_mounts_do_not_expose_administration_or_docker(self):
        self.assertTrue(self.compose["networks"]["fabric"]["internal"])
        for name, service in self.compose["services"].items():
            for port in service.get("ports", []):
                self.assertTrue(port.startswith("127.0.0.1:"))
            if name.startswith("ca.") or name == "tools":
                self.assertFalse(service.get("ports"))
                self.assertEqual(service["networks"], ["fabric"])
            self.assertNotIn("docker.sock", json.dumps(service))
            if name.startswith("peer0") or name.startswith("orderer0"):
                self.assertEqual(set(service["networks"]), {"fabric", "access"})
                mounts = [mount for mount in service["volumes"] if isinstance(mount, dict)]
                self.assertTrue(all(mount["read_only"] for mount in mounts))
                self.assertFalse(any("/ca/" in mount["source"] for mount in mounts))

    def test_endorsement_and_lifecycle_require_both_organizations(self):
        policies = self.profile["Application"]["Policies"]
        for policy in ("Endorsement", "LifecycleEndorsement"):
            self.assertEqual(policies[policy]["Rule"], "AND('RegistryMSP.peer', 'PilotDistrictMSP.peer')")
        self.assertEqual(policies["Admins"]["Rule"], "ALL Admins")
        for group in (self.profile, self.profile["Orderer"]):
            self.assertEqual(group["Policies"]["Admins"]["Rule"],
                             "AND('RegistryMSP.admin', 'PilotDistrictMSP.admin', 'OrdererMSP.admin')")

    def test_tls_and_dedicated_orderer_admin_trust(self):
        environment = self.compose["services"]["orderer0.orderer"]["environment"]
        for key in ("ORDERER_GENERAL_TLS_ENABLED", "ORDERER_ADMIN_TLS_ENABLED",
                    "ORDERER_ADMIN_TLS_CLIENTAUTHREQUIRED", "ORDERER_CHANNELPARTICIPATION_ENABLED"):
            self.assertEqual(environment[key], "true")
        self.assertIn("admin-trust", environment["ORDERER_ADMIN_TLS_CLIENTROOTCAS"])
        self.assertEqual(environment["ORDERER_GENERAL_BOOTSTRAPMETHOD"], "none")
        for peer in ("peer0.registry", "peer0.district"):
            env = self.compose["services"][peer]["environment"]
            self.assertEqual(env["CORE_PEER_TLS_ENABLED"], "true")
            self.assertEqual(env["CORE_VM_ENDPOINT"], "")
            self.assertEqual(env["CORE_LEDGER_STATE_STATEDATABASE"], "goleveldb")

    def test_versions_and_ca_template(self):
        versions = read(DEV / "versions.json")
        for name, service in self.compose["services"].items():
            if name == "tools":
                continue
            self.assertEqual(service["image"].split(":")[-1],
                             versions["fabric_ca"] if name.startswith("ca.") else versions["fabric"])
            self.assertEqual(service["platform"], versions["platform"])
        ca = read(DEV / "ca-template.json")
        self.assertEqual(ca["registry"]["identities"], [])
        self.assertTrue(ca["tls"]["enabled"])
        self.assertEqual(ca["tls"]["certfile"], "tls-cert.pem")
        self.assertFalse(ca["debug"])
        self.assertEqual(self.profile["Orderer"]["OrdererType"], "etcdraft")
        self.assertEqual(len(self.profile["Orderer"]["EtcdRaft"]["Consenters"]), 1)
        self.assertNotIn("Consortium", self.profile)


class BootstrapSafeguards(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="dlrbvp-phase4-")
        self.base = Path(self.temp.name).resolve()
        self.addCleanup(self.temp.cleanup)
        for name in ("versions.json", "compose.yaml", "configtx.yaml", "ca-template.json"):
            (self.base / name).write_bytes((DEV / name).read_bytes())
        self.runtime = self.base / ".runtime"
        for target, attribute, value in [(dev, "BASE", self.base), (dev, "RUNTIME", self.runtime),
                                         (container, "RUNTIME", self.runtime)]:
            patcher = patch.object(target, attribute, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_preparation_reuses_secrets_and_rejects_configuration_drift(self):
        dev.prepare()
        path = self.runtime / "ca/registry/fabric-ca-server-config.yaml"
        original = path.read_bytes()
        dev.prepare()
        self.assertEqual(path.read_bytes(), original)
        self.assertEqual(len(read(path)["registry"]["identities"][0]["pass"]), 64)
        with (self.base / "configtx.yaml").open("a") as output:
            output.write("\n")
        with self.assertRaisesRegex(ValueError, "differs"):
            dev.prepare()
        self.assertEqual(path.read_bytes(), original)

    def test_unrecognized_runtime_is_preserved(self):
        self.runtime.mkdir()
        sentinel = self.runtime / "existing-key"
        sentinel.write_text("preserve")
        with self.assertRaisesRegex(ValueError, "Unrecognized"):
            dev.prepare()
        self.assertEqual(sentinel.read_text(), "preserve")

    def test_existing_tools_are_reused_without_rebuilding(self):
        with patch.object(dev, "run") as run:
            dev.ensure_tools()
        self.assertEqual(run.call_count, 1)
        self.assertEqual(run.call_args.args[0][:3], ["docker", "image", "inspect"])

    def test_missing_tools_use_the_explicit_default_builder(self):
        missing = dev.subprocess.CalledProcessError(1, "inspect", stderr="Error: No such image: tools")
        with patch.object(dev, "run", side_effect=[missing, None]) as run:
            dev.ensure_tools()
        self.assertEqual(run.call_args.args[0][-4:], ["build", "--builder", "default", "tools"])

    def test_daemon_error_does_not_trigger_an_unnecessary_build(self):
        failure = dev.subprocess.CalledProcessError(1, "inspect", stderr="daemon unavailable")
        with patch.object(dev, "run", side_effect=failure) as run:
            with self.assertRaises(dev.subprocess.CalledProcessError):
                dev.ensure_tools()
        self.assertEqual(run.call_count, 1)

    def test_mismatched_installed_tools_manifest_is_rejected(self):
        installed = dict(dev.MANIFEST, fabric="0.0.0")
        with patch.object(Path, "read_text", return_value=json.dumps(installed)):
            with patch.object(container, "command") as command:
                with self.assertRaisesRegex(RuntimeError, "differs from the reviewed"):
                    container.check_versions(dev.MANIFEST)
                command.assert_not_called()

    def test_old_ca_state_without_config_is_not_replaced(self):
        dev.prepare()
        ca = self.runtime / "ca/registry"
        (ca / "fabric-ca-server-config.yaml").rename(ca / "original-config.saved")
        with self.assertRaisesRegex(ValueError, "CA configuration missing"):
            dev.prepare()

    def test_existing_project_volumes_prevent_fresh_identities(self):
        with patch.object(dev, "run") as run:
            run.return_value.stdout = "existing-ledger"
            with self.assertRaisesRegex(ValueError, "Existing project"):
                dev.check_materials()
        self.assertFalse(self.runtime.exists())

    def test_material_change_is_detected_before_startup(self):
        dev.prepare()
        key = self.runtime / "private.key"
        key.write_bytes(b"original")
        dev.write_private(self.runtime / "materials.json",
                          json.dumps({"private.key": hashlib.sha256(b"original").hexdigest()}))
        dev.check_materials()
        key.write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "Missing/changed"):
            dev.check_materials()

    def test_interrupted_enrollment_does_not_generate_replacement_keys(self):
        pending = self.runtime / "msp.pending"
        pending.mkdir(parents=True)
        (pending / "existing-key").write_text("preserve")
        with patch.object(container, "command") as command:
            with self.assertRaisesRegex(RuntimeError, "Interrupted enrollment"):
                container.enroll_msp("registry", "synthetic", "synthetic-secret", self.runtime / "msp")
            command.assert_not_called()
        self.assertEqual((pending / "existing-key").read_text(), "preserve")

    def test_copy_does_not_overwrite_persisted_material(self):
        source, destination = self.base / "source", self.base / "destination"
        source.write_text("new")
        destination.write_text("old")
        with self.assertRaisesRegex(RuntimeError, "Refusing to replace"):
            container.copy(source, destination)
        self.assertEqual(destination.read_text(), "old")

    def test_genesis_mismatch_is_not_regenerated(self):
        artifacts = self.runtime / "artifacts"
        artifacts.mkdir(parents=True)
        block = artifacts / "registry-proof.block"
        block.write_bytes(b"preserved")
        block.with_suffix(".sha256").write_text("wrong")
        with patch.object(container, "command") as command:
            with self.assertRaisesRegex(RuntimeError, "fingerprint"):
                container.generate()
            command.assert_not_called()
        self.assertEqual(block.read_bytes(), b"preserved")

    def test_inactive_orderer_is_not_a_readiness_pass(self):
        with patch.object(container, "command", return_value='Status: 200\n{"status":"inactive","consensusRelation":"consenter"}'):
            with self.assertRaisesRegex(RuntimeError, "not yet an active"):
                container.orderer_status()

    def test_verification_rejects_a_peers_different_genesis(self):
        artifacts = self.runtime / "artifacts"
        artifacts.mkdir(parents=True)
        original = artifacts / "registry-proof.block"
        original.write_bytes(b"preserved-genesis")

        def peer_response(args, env):
            if args[:3] == ["peer", "channel", "getinfo"]:
                return '{"height": 1}'
            self.assertEqual(args[:4], ["peer", "channel", "fetch", "0"])
            # An orderer fetch could mask a peer joined to a different genesis.
            self.assertNotIn("-o", args)
            self.assertEqual(env["CORE_PEER_ADDRESS"], "peer0.registry:7051")
            Path(args[4]).write_bytes(b"different-peer-genesis")
            return "Received block: 0"

        with patch.object(container, "orderer_status", return_value={"height": 1}):
            with patch.object(container, "command", side_effect=peer_response):
                with self.assertRaisesRegex(RuntimeError, "differs from the preserved"):
                    container.verify(dev.MANIFEST)
        self.assertEqual(original.read_bytes(), b"preserved-genesis")

    def test_secret_redaction(self):
        dev.prepare()
        secret = container.bootstrap_secret("registry")
        output = container.redact(f"https://bootstrap:{secret}@ca.registry:7054 error secret={secret}")
        self.assertNotIn(secret, output)
        self.assertIn("[redacted]", output)


class GenesisComparison(unittest.TestCase):
    @staticmethod
    def block(header=b"header", transaction=b"envelope", validation=b"", signature=b"signature"):
        def field(tag, value):
            # These small synthetic fields all have single-byte lengths.
            return bytes([(tag << 3) | 2, len(value)]) + value
        metadata = b"".join(field(1, value) for value in (signature, b"", validation, b"", b""))
        return field(1, header) + field(2, field(1, transaction)) + field(3, metadata)

    def test_valid_filter_preserves_exact_header_and_transaction_bytes(self):
        original = self.block()
        self.assertTrue(container.same_genesis(original, original))
        self.assertTrue(container.same_genesis(original, self.block(validation=b"\x00")))

    def test_other_changes_and_malformed_blocks_are_rejected(self):
        original = self.block()
        for changed in (self.block(header=b"changed"), self.block(transaction=b"changed"),
                        self.block(validation=b"\x0b"), self.block(signature=b"changed"),
                        original[:-1], original + b"\xff", original + b"\x20\x00",
                        original + b"\x22\xff\xff\xff\xff\xff\xff\xff\xff\xff\x02"):
            with self.subTest(changed=changed):
                self.assertFalse(container.same_genesis(original, changed))


class BinaryDownloadSafeguards(unittest.TestCase):
    def test_checksum_failure_extracts_nothing(self):
        with tempfile.TemporaryDirectory(prefix="dlrbvp-archive-") as directory:
            with patch.object(fetch_tools.urllib.request, "urlopen", return_value=io.BytesIO(b"untrusted")):
                with self.assertRaisesRegex(ValueError, "checksum mismatch"):
                    fetch_tools.install(read(DEV / "versions.json"), Path(directory))
            self.assertEqual(list(Path(directory).iterdir()), [])

    def test_allowlisted_member_cannot_be_a_symlink(self):
        archive = io.BytesIO()
        with tarfile.open(fileobj=archive, mode="w:gz") as bundle:
            member = tarfile.TarInfo("bin/peer")
            member.type = tarfile.SYMTYPE
            member.linkname = "../../outside"
            bundle.addfile(member)
        payload = archive.getvalue()
        manifest = read(DEV / "versions.json")
        manifest["fabric_archive_sha256"] = hashlib.sha256(payload).hexdigest()
        with tempfile.TemporaryDirectory(prefix="dlrbvp-archive-") as directory:
            with patch.object(fetch_tools.urllib.request, "urlopen", return_value=io.BytesIO(payload)):
                with self.assertRaisesRegex(ValueError, "Not a regular"):
                    fetch_tools.install(manifest, Path(directory))
            self.assertEqual(list(Path(directory).iterdir()), [])


class ProofContracts(unittest.TestCase):
    def test_frozen_bytes_and_mutations(self):
        fixture = read(BLOCKCHAIN / "fixtures/proof-commitments.json")
        for vector in fixture["vectors"]:
            nonce = bytes.fromhex(vector["nonceHex"])
            self.assertEqual(len(nonce), 32)
            envelope = vector["canonicalEnvelope"].encode("utf-8")
            prefix = fixture["domain"].encode("utf-8") + b"\x00"
            hash_bytes = lambda data: hashlib.sha256(data).hexdigest()
            self.assertEqual(hash_bytes(prefix + nonce + envelope), vector["expectedCommitment"])
            for changed in (b"wrong-domain\x00" + nonce + envelope,
                            prefix + bytes([nonce[0] ^ 1]) + nonce[1:] + envelope,
                            prefix + nonce + envelope + b" "):
                self.assertNotEqual(hash_bytes(changed), vector["expectedCommitment"])

    def test_public_schema_is_a_closed_allowlist(self):
        schema = read(BLOCKCHAIN / "contracts/proof-schema-v1.public.schema.json")
        self.assertFalse(schema["additionalProperties"])
        self.assertEqual(set(schema["required"]), set(schema["properties"]))
        self.assertFalse(schema["properties"]["dependencies"]["items"]["additionalProperties"])
        for private in ("nonce", "preimage", "documentSha256", "geometry", "signature", "ownerName", "url"):
            self.assertNotIn(private, schema["properties"])
        events = schema["properties"]["eventName"]["enum"]
        self.assertEqual(len(events), len(set(events)))
        for alias in ("CertificateSuperseeded", "EncumbranceDischarged", "DocumentHashAnchored"):
            self.assertNotIn(alias, events)
        self.assertEqual(schema["properties"]["sequence"]["type"], "string")

    def test_certificate_graph_has_no_issuance_publication_cycle(self):
        fixture = read(BLOCKCHAIN / "fixtures/certificate-dependencies.json")
        nodes = {node["id"]: node for node in fixture["nodes"]}
        self.assertEqual(len(nodes), len(fixture["nodes"]))
        graph = {name: node["dependsOn"] for name, node in nodes.items()}
        self.assertTrue(all(dependency in graph for deps in graph.values() for dependency in deps))
        order = list(graphlib.TopologicalSorter(graph).static_order())
        self.assertLess(order.index("evidence-prepared"), order.index("guarded-issuance"))
        self.assertLess(order.index("issued-proof"), order.index("guarded-publication"))
        self.assertEqual(sum(node["event"] == "CertificateIssued" for node in nodes.values()), 1)
        for stage in ("guarded-issuance", "guarded-publication"):
            self.assertTrue({"currentRights", "currentAuthority", "restrictions", "finalSignedBytes", "policy"}
                            <= set(nodes[stage]["guards"]))
        cycle = copy.deepcopy(graph)
        cycle["guarded-issuance"].append("guarded-publication")
        with self.assertRaises(graphlib.CycleError):
            tuple(graphlib.TopologicalSorter(cycle).static_order())


if __name__ == "__main__":
    unittest.main()
