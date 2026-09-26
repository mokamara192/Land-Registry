"""Administrative steps executed in the isolated Linux tools container.

Only synthetic development identities are supported. No chaincode is installed.
"""
import argparse
import base64
import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import socket
import ssl
import subprocess
import sys
import time
import urllib.error
import urllib.request

BASE = Path("/workspace")
RUNTIME = Path("/runtime")


def private_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with path.open("x", encoding="utf-8") as output:
        os.chmod(path, 0o600)
        json.dump(value, output, indent=2)


def redact(text):
    text = re.sub(r"(https://)[^\s/@]+:[^\s/@]+@", r"\1[redacted]@", text)
    for file in RUNTIME.glob("registrations/*/*.json"):
        text = text.replace(json.loads(file.read_text())["secret"], "[redacted]")
    for file in RUNTIME.glob("ca/*/fabric-ca-server-config.yaml"):
        text = text.replace(json.loads(file.read_text())["registry"]["identities"][0]["pass"], "[redacted]")
    return text


def command(args, env=None):
    result = subprocess.run(args, text=True, capture_output=True,
                            env={**os.environ, **(env or {})}, timeout=60)
    text = redact(result.stdout + result.stderr)
    if result.returncode:
        raise RuntimeError(f"{args[0]} failed: {text}")
    return text


def check_versions(versions):
    installed = json.loads(Path("/opt/dlrbvp/versions.json").read_text())
    for key in ("fabric", "fabric_ca", "fabric_archive_sha256", "platform"):
        if installed[key] != versions[key]:
            raise RuntimeError("Tools image differs from the reviewed version manifest; rebuild it explicitly")
    peer = command(["peer", "version"])
    ca = command(["fabric-ca-client", "version"])
    if not re.search(r"Version:\s*v?" + re.escape(versions["fabric"]) + r"(?:\s|$)", peer):
        raise RuntimeError("Unexpected installed peer CLI version")
    if not re.search(r"Version:\s*v?" + re.escape(versions["fabric_ca"]) + r"(?:\s|$)", ca):
        raise RuntimeError("Unexpected installed CA client version")
    print("Installed tools match the reviewed Fabric and CA release manifest.")


def single(folder):
    files = [file for file in folder.iterdir() if file.is_file()]
    if len(files) != 1:
        raise RuntimeError(f"Expected exactly one file in {folder}; inspect existing identity")
    return files[0]


def copy(source, destination):
    destination.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    if destination.exists():
        if destination.read_bytes() != source.read_bytes():
            raise RuntimeError(f"Refusing to replace persisted material: {destination}")
        return
    with destination.open("xb") as output:
        os.chmod(destination, 0o600)
        output.write(source.read_bytes())


def wait_for_ca(slug):
    # The generated TLS leaf is signed by this CA; trust its preserved issuer.
    cert = RUNTIME / "ca" / slug / "ca-cert.pem"
    last_error = "CA has not reported success"
    for _ in range(30):
        try:
            context = ssl.create_default_context(cafile=str(cert))
            request = urllib.request.Request(f"https://ca.{slug}:7054/cainfo", data=b"{}",
                                             headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(request, context=context, timeout=2) as response:
                if json.load(response).get("success"):
                    return
        except (OSError, urllib.error.URLError, ValueError) as error:
            last_error = str(error)
        time.sleep(1)
    raise RuntimeError(f"CA {slug} not ready with its local TLS trust anchor: {last_error}")


def ca_config(slug, identity, secret, msp):
    return {"url": f"https://{identity}:{secret}@ca.{slug}:7054",
            "caname": f"ca.{slug}", "mspdir": str(msp),
            "tls": {"certfiles": [str(RUNTIME / "ca" / slug / "ca-cert.pem")]},
            "csr": {"hosts": [], "keyrequest": {"algo": "ecdsa", "size": 256}}}


def check_tls_endpoint(host, port, issuer):
    context = ssl.create_default_context(cafile=str(issuer))
    with socket.create_connection((host, port), timeout=5) as connection:
        with context.wrap_socket(connection, server_hostname=host):
            pass
    try:
        with socket.create_connection((host, port), timeout=5) as connection:
            with context.wrap_socket(connection, server_hostname="wrong-hostname.invalid"):
                pass
    except ssl.SSLCertVerificationError as error:
        if error.verify_code != 62:  # X509_V_ERR_HOSTNAME_MISMATCH
            raise
    else:
        raise RuntimeError("Incorrect TLS hostname was accepted")


def enroll_msp(slug, identity, secret, target, tls=False, hosts=None):
    if target.exists():
        single(target / "signcerts")
        single(target / "keystore")
        return
    pending = target.with_name(target.name + ".pending")
    config = pending.with_suffix(pending.suffix + ".json")
    if pending.exists() or config.exists():
        raise RuntimeError(f"Interrupted enrollment at {pending}. Preserve it; see recovery runbook.")
    settings = ca_config(slug, identity, secret, pending)
    settings["csr"]["hosts"] = hosts or []
    if tls:
        settings["enrollment"] = {"profile": "tls"}
    private_json(config, settings)
    command(["fabric-ca-client", "enroll", "--config", str(config)])
    single(pending / "signcerts")
    single(pending / "keystore")
    pending.rename(target)


def register(slug, identity, kind, submit=False):
    record = RUNTIME / "registrations" / slug / (identity + ".json")
    if not record.exists():
        private_json(record, {"secret": secrets.token_hex(32)})
    secret = json.loads(record.read_text())["secret"]
    admin = RUNTIME / "registrars" / slug
    config = record.with_suffix(".yaml")
    if not config.exists():
        settings = ca_config(slug, "bootstrap", bootstrap_secret(slug), admin / "msp")
        settings["id"] = {"name": identity, "secret": secret, "type": kind,
                          "affiliation": "", "maxenrollments": 2,
                          "attributes": [{"name": "dlrbvp.submit", "value": "true",
                                          "ecert": True}] if submit else []}
        private_json(config, settings)
    marker = record.with_suffix(".registered")
    if not marker.exists():
        try:
            command(["fabric-ca-client", "register", "--config", str(config)])
        except RuntimeError as error:
            if "already registered" not in str(error).lower():
                raise
            # The persisted secret is reused; subsequent enrollment authenticates it.
        marker.write_text("registered\n")
    return secret


def bootstrap_secret(slug):
    path = RUNTIME / "ca" / slug / "fabric-ca-server-config.yaml"
    return json.loads(path.read_text())["registry"]["identities"][0]["pass"]


def node_ous(msp):
    certificate = "cacerts/" + single(msp / "cacerts").name
    config = {"NodeOUs": {"Enable": True, **{
        name + "OUIdentifier": {"Certificate": certificate,
                                "OrganizationalUnitIdentifier": role}
        for name, role in [("Client", "client"), ("Peer", "peer"),
                           ("Admin", "admin"), ("Orderer", "orderer")]}}}
    path = msp / "config.yaml"
    if not path.exists():
        private_json(path, config)
    elif json.loads(path.read_text()) != config:
        raise RuntimeError(f"Unexpected existing NodeOU configuration: {path}")


def normalized_tls(tls_msp, output):
    copy(single(tls_msp / "signcerts"), output / "server.crt")
    copy(single(tls_msp / "keystore"), output / "server.key")
    copy(single(tls_msp / "tlscacerts"), output / "ca.crt")


def enroll(versions):
    os.umask(0o077)
    for org in versions["organizations"]:
        slug = org["slug"]
        wait_for_ca(slug)
        enroll_msp(slug, "bootstrap", bootstrap_secret(slug), RUNTIME / "registrars" / slug / "msp")
        if slug == "admin":
            identity = "orderer-admin-tls"
            secret = register(slug, identity, "client")
            path = RUNTIME / "identities" / slug / identity
            enroll_msp(slug, identity, secret, path / "tls-msp", tls=True, hosts=[identity])
            normalized_tls(path / "tls-msp", path / "tls")
            copy(path / "tls" / "ca.crt", RUNTIME / "admin-trust" / "ca.crt")
            continue
        identities = [(org["node"], org["type"], False), (slug + "-admin", "admin", False)]
        if org["type"] == "peer":
            identities.append((slug + "-gateway", "client", True))
        for identity, kind, submit in identities:
            secret = register(slug, identity, kind, submit)
            path = RUNTIME / "identities" / slug / identity
            enroll_msp(slug, identity, secret, path / "msp")
            node_ous(path / "msp")
            if identity == org["node"]:
                enroll_msp(slug, identity, secret, path / "tls-msp", tls=True,
                           hosts=[identity, "localhost", "127.0.0.1"])
                normalized_tls(path / "tls-msp", path / "tls")
        public = RUNTIME / "organizations" / slug / "msp"
        node = RUNTIME / "identities" / slug / org["node"]
        copy(single(node / "msp" / "cacerts"), public / "cacerts" / "ca.pem")
        copy(node / "tls" / "ca.crt", public / "tlscacerts" / "ca.pem")
        node_ous(public)
    print("Synthetic identities enrolled; organizational MSPs contain no private keys.")


def generate():
    block = RUNTIME / "artifacts" / "registry-proof.block"
    marker = block.with_suffix(".sha256")
    if block.exists():
        if not marker.exists() or marker.read_text().strip() != hashlib.sha256(block.read_bytes()).hexdigest():
            raise RuntimeError("Existing genesis block has no matching fingerprint; inspect before proceeding")
        inspect_genesis()
        return
    if marker.exists():
        raise RuntimeError("Genesis block is missing; recover the original block, do not regenerate it")
    block.parent.mkdir(parents=True, exist_ok=True)
    command(["configtxgen", "-configPath", str(BASE), "-profile", "RegistryProofDev",
             "-channelID", "registry-proof", "-outputBlock", str(block)])
    marker.write_text(hashlib.sha256(block.read_bytes()).hexdigest() + "\n")
    inspect_genesis()
    print("Application-channel genesis generated with the reviewed policies.")


def orderer_args():
    identity = RUNTIME / "identities" / "admin" / "orderer-admin-tls" / "tls"
    return ["-o", "orderer0.orderer:7053", "--ca-file",
            str(RUNTIME / "identities/orderer/orderer0.orderer/tls/ca.crt"),
            "--client-cert", str(identity / "server.crt"), "--client-key", str(identity / "server.key")]


def response_json(output):
    return json.JSONDecoder().raw_decode(output[output.index("{"):])[0]


def peer_env(org):
    return {"CORE_PEER_LOCALMSPID": org["msp"], "CORE_PEER_ADDRESS": org["node"] + ":7051",
            "CORE_PEER_MSPCONFIGPATH": str(RUNTIME / "identities" / org["slug"] / (org["slug"] + "-admin") / "msp"),
            "CORE_PEER_TLS_ENABLED": "true",
            "CORE_PEER_TLS_ROOTCERT_FILE": str(RUNTIME / "identities" / org["slug"] / org["node"] / "tls" / "ca.crt")}


def retry(operation):
    last = None
    for _ in range(20):
        try:
            return operation()
        except (RuntimeError, ValueError, subprocess.TimeoutExpired) as error:
            last = error
            time.sleep(1)
    raise RuntimeError(f"Node readiness timed out: {last}")


def orderer_status():
    status = response_json(command(["osnadmin", "channel", "list", "--channelID", "registry-proof"] + orderer_args()))
    if status.get("status") != "active" or status.get("consensusRelation") != "consenter":
        raise RuntimeError("Orderer is not yet an active channel consenter")
    return status


def join(versions):
    listing = retry(lambda: response_json(command(["osnadmin", "channel", "list"] + orderer_args())))
    if "channels" not in listing:
        raise RuntimeError(f"Unexpected participation response: {listing}")
    if "registry-proof" not in [channel["name"] for channel in (listing["channels"] or [])]:
        command(["osnadmin", "channel", "join", "--channelID", "registry-proof", "--config-block",
                 str(RUNTIME / "artifacts/registry-proof.block")] + orderer_args())
    retry(orderer_status)
    for org in versions["organizations"]:
        if org["type"] != "peer":
            continue
        env = peer_env(org)
        listing = retry(lambda: command(["peer", "channel", "list"], env))
        if "registry-proof" not in [line.strip() for line in listing.splitlines()]:
            command(["peer", "channel", "join", "-b", str(RUNTIME / "artifacts/registry-proof.block")], env)
    print("Orderer and both peers joined registry-proof.")


def length_delimited_fields(data):
    """Read the bytes-only Block/BlockData/BlockMetadata protobuf containers.

    Leave nested headers and transaction envelopes as their original bytes.
    Reject unsupported wire types and truncated fields instead of normalizing them.
    """
    position = 0

    def varint():
        nonlocal position
        value = 0
        for shift in range(0, 70, 7):
            if position >= len(data):
                raise ValueError("Truncated protobuf integer")
            byte = data[position]
            position += 1
            if shift == 63 and byte > 1:
                raise ValueError("Oversized protobuf integer")
            value |= (byte & 127) << shift
            if byte < 128:
                return value
        raise ValueError("Oversized protobuf integer")

    fields = []
    while position < len(data):
        tag = varint()
        if tag & 7 != 2 or tag >> 3 == 0:
            raise ValueError("Unexpected protobuf field")
        size = varint()
        if size > len(data) - position:
            raise ValueError("Truncated protobuf field")
        fields.append((tag >> 3, data[position:position + size]))
        position += size
    return fields


def same_genesis(original, fetched):
    """Allow only Fabric's VALID transaction-filter addition to block zero."""
    try:
        expected_fields = length_delimited_fields(original)
        actual_fields = length_delimited_fields(fetched)
        expected, actual = dict(expected_fields), dict(actual_fields)
        if (len(expected_fields) != 3 or len(actual_fields) != 3
                or set(expected) != {1, 2, 3} or set(actual) != {1, 2, 3}):
            return False
        if any(expected[field] != actual[field] for field in (1, 2)):
            return False
        expected_metadata = length_delimited_fields(expected[3])
        actual_metadata = length_delimited_fields(actual[3])
        transactions = length_delimited_fields(expected[2])
        if (len(transactions) != 1 or transactions[0][0] != 1
                or len(expected_metadata) != 5 or len(actual_metadata) != 5
                or any(tag != 1 for tag, _ in expected_metadata + actual_metadata)):
            return False
        if expected_metadata[2] == (1, b"") and actual_metadata[2] == (1, b"\x00"):
            actual_metadata[2] = (1, b"")
        return expected_metadata == actual_metadata
    except ValueError:
        return False


def verify(versions):
    status = retry(orderer_status)
    if status.get("height", 0) < 1:
        raise RuntimeError("Orderer has no channel block")
    block = RUNTIME / "artifacts/registry-proof.block"
    digest = hashlib.sha256(block.read_bytes()).hexdigest()
    results = {}
    fetched_digests = {}
    chaincode = {}
    for org in versions["organizations"]:
        if org["type"] != "peer":
            continue
        output = retry(lambda: command(["peer", "channel", "getinfo", "-c", "registry-proof"], peer_env(org)))
        info = response_json(output)
        if info.get("height", 0) < 1:
            raise RuntimeError(f"Peer {org['node']} has no channel block")
        fetched = RUNTIME / "artifacts" / (org["slug"] + "-fetched.block")
        # With no ordering endpoint, fetch through this peer's TLS deliver service.
        command(["peer", "channel", "fetch", "0", str(fetched), "-c", "registry-proof"], peer_env(org))
        if not same_genesis(block.read_bytes(), fetched.read_bytes()):
            raise RuntimeError("Fetched channel genesis differs from the preserved bootstrap block")
        fetched_digests[org["node"]] = hashlib.sha256(fetched.read_bytes()).hexdigest()
        results[org["node"]] = info["height"]
        installed = response_json(command(["peer", "lifecycle", "chaincode", "queryinstalled",
                                           "--output", "json"], peer_env(org)))
        committed = response_json(command(["peer", "lifecycle", "chaincode", "querycommitted",
                                           "-C", "registry-proof", "--output", "json"], peer_env(org)))
        chaincode[org["node"]] = {"installed": installed.get("installed_chaincodes", []),
                                 "committed": committed.get("chaincode_definitions", [])}
    print(json.dumps({"channel": "registry-proof", "genesis_sha256": digest,
                      "peer_heights": results, "orderer_height": status["height"],
                      "peer_genesis_file_sha256": fetched_digests,
                      "chaincode_installed": any(value["installed"] for value in chaincode.values()),
                      "chaincode_inventory": chaincode}, indent=2))


def inspect_genesis():
    """Validate the actual encoded genesis before starting ledger nodes."""
    block = RUNTIME / "artifacts/registry-proof.block"
    decoded = response_json(command(["configtxgen", "-inspectBlock", str(block)]))
    payload = decoded["data"]["data"][0]["payload"]
    if payload["header"]["channel_header"]["channel_id"] != "registry-proof":
        raise RuntimeError("Unexpected channel in decoded genesis")
    group = payload["data"]["config"]["channel_group"]
    application, ordering = group["groups"]["Application"], group["groups"]["Orderer"]
    if set(application["groups"]) != {"RegistryMSP", "PilotDistrictMSP"}:
        raise RuntimeError("Unexpected application MSP membership")
    if set(ordering["groups"]) != {"OrdererMSP"}:
        raise RuntimeError("Unexpected ordering MSP membership")
    for slug, msp_id, current in (("registry", "RegistryMSP", application),
                                  ("district", "PilotDistrictMSP", application),
                                  ("orderer", "OrdererMSP", ordering)):
        msp = current["groups"][msp_id]["values"]["MSP"]["value"]["config"]
        if msp["name"] != msp_id:
            raise RuntimeError("Unexpected decoded MSP identifier")
        directory = RUNTIME / "organizations" / slug / "msp"
        for field, folder in (("root_certs", "cacerts"), ("tls_root_certs", "tlscacerts")):
            if [base64.b64decode(value, validate=True) for value in msp[field]] != [single(directory / folder).read_bytes()]:
                raise RuntimeError("Decoded MSP trust roots differ from preserved enrollment roots")
        if not msp["fabric_node_ous"]["enable"]:
            raise RuntimeError("Decoded MSP does not enable NodeOUs")

    def signature_policy(policy, expected_msps, expected_role):
        value = policy["policy"]["value"]
        identities = value["identities"]
        principals = {item["principal"]["msp_identifier"] for item in identities}
        rule = value["rule"]["n_out_of"]
        if principals != set(expected_msps) or int(rule["n"]) != len(expected_msps):
            raise RuntimeError("Decoded signature threshold or membership differs")
        if len(identities) != len(expected_msps) or len(rule["rules"]) != len(expected_msps):
            raise RuntimeError("Unexpected decoded policy cardinality")
        if {int(item["signed_by"]) for item in rule["rules"]} != set(range(len(identities))):
            raise RuntimeError("Decoded policy does not reference distinct signers")
        if any(item["principal"]["role"] != expected_role for item in identities):
            raise RuntimeError("Unexpected decoded principal role")

    for name in ("Endorsement", "LifecycleEndorsement"):
        signature_policy(application["policies"][name], ["RegistryMSP", "PilotDistrictMSP"], "PEER")
    for current in (group, ordering):
        signature_policy(current["policies"]["Admins"], ["RegistryMSP", "PilotDistrictMSP", "OrdererMSP"], "ADMIN")
    admin_policy = application["policies"]["Admins"]["policy"]["value"]
    if admin_policy != {"rule": "ALL", "sub_policy": "Admins"}:
        raise RuntimeError("Application administration differs from ALL Admins")
    for current in (group, application, ordering, *application["groups"].values(), *ordering["groups"].values()):
        if current["mod_policy"] != "Admins":
            raise RuntimeError("Unexpected configuration modification policy")
        for collection in (current["values"], current["policies"]):
            if any(item["mod_policy"] != "Admins" for item in collection.values()):
                raise RuntimeError("Unexpected value/policy modification authority")
    expected_acls = json.loads((BASE / "configtx.yaml").read_text())["Profiles"]["RegistryProofDev"]["Application"]["ACLs"]
    actual_acls = application["values"]["ACLs"]["value"]["acls"]
    if any(actual_acls.get(resource, {}).get("policy_ref") != policy for resource, policy in expected_acls.items()):
        raise RuntimeError("Generated ACL does not match the reviewed resource policy")
    for current, capability in ((group, "V2_0"), (ordering, "V2_0"), (application, "V2_5")):
        if set(current["values"]["Capabilities"]["value"]["capabilities"]) != {capability}:
            raise RuntimeError("Unexpected channel capabilities")
    if ordering["values"]["ConsensusType"]["value"]["type"] != "etcdraft":
        raise RuntimeError("Unexpected ordering consensus")

    return ["decoded-membership-policies-capabilities", "decoded-msp-trust-roots",
            "configuration-mod-policy-hierarchy"]


def audit(versions):
    """Live configuration and access probes; never install or invoke business chaincode."""
    orderer_status()
    block = RUNTIME / "artifacts/registry-proof.block"
    checks = inspect_genesis()
    for org in versions["organizations"]:
        check_tls_endpoint("ca." + org["slug"], 7054,
                           RUNTIME / "ca" / org["slug"] / "ca-cert.pem")
    checks.append("ca-tls-hostnames-and-trust")
    for org in versions["organizations"]:
        if not org["node"]:
            continue
        node = RUNTIME / "identities" / org["slug"] / org["node"]
        port = 7051 if org["type"] == "peer" else 7050
        check_tls_endpoint(org["node"], port, node / "tls/ca.crt")
        certificate = single(node / "msp/signcerts")
        subject = command(["openssl", "x509", "-in", str(certificate), "-noout", "-subject", "-nameopt", "RFC2253"])
        if f"OU={org['type']}" not in subject:
            raise RuntimeError("Node certificate has an unexpected organizational unit")
        if org["type"] == "peer":
            gateway = RUNTIME / "identities" / org["slug"] / (org["slug"] + "-gateway") / "msp/signcerts"
            certificate_text = command(["openssl", "x509", "-in", str(single(gateway)), "-text", "-noout"])
            if not re.search(r'"dlrbvp.submit"\s*:\s*"true"', certificate_text):
                raise RuntimeError("Gateway submitting attribute missing from issued certificate")
    checks.extend(["node-ous-and-gateway-attributes", "tls-correct-hostnames", "tls-wrong-hostnames-rejected"])

    wrong = orderer_args()
    wrong[wrong.index("--client-cert") + 1] = str(RUNTIME / "identities/orderer/orderer0.orderer/tls/server.crt")
    wrong[wrong.index("--client-key") + 1] = str(RUNTIME / "identities/orderer/orderer0.orderer/tls/server.key")
    try:
        output = command(["osnadmin", "channel", "list"] + wrong)
    except RuntimeError as error:
        output = str(error)
    if not re.search(r"(?i)(bad certificate|certificate required|unknown certificate authority|unknown ca)", output):
        raise RuntimeError("Wrong administrative issuer did not produce the expected TLS rejection")
    checks.append("ordinary-node-tls-identity-denied-admin-api")

    registry = next(org for org in versions["organizations"] if org["slug"] == "registry")
    wrong_env = peer_env(registry)
    wrong_env["CORE_PEER_LOCALMSPID"] = "OrdererMSP"
    wrong_env["CORE_PEER_MSPCONFIGPATH"] = str(RUNTIME / "identities/orderer/orderer-admin/msp")
    try:
        command(["peer", "channel", "getinfo", "-c", "registry-proof"], wrong_env)
    except RuntimeError as error:
        if not re.search(r"(?i)(access denied|failed evaluating policy|authorization|not satisfied)", str(error)):
            raise
    else:
        raise RuntimeError("Ordering organization unexpectedly passed application query ACL")
    checks.append("non-application-msp-denied-peer-query")
    report = {"observed_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
              "channel": "registry-proof", "genesis_sha256": hashlib.sha256(block.read_bytes()).hexdigest(),
              "passed": checks, "business_chaincode_tested": False,
              "peer_version": command(["peer", "version"]).strip(),
              "ca_client_version": command(["fabric-ca-client", "version"]).strip()}
    (RUNTIME / "artifacts/runtime-audit.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["versions", "enroll", "generate", "join", "verify", "audit"])
    action = parser.parse_args().command
    versions = json.loads((BASE / "versions.json").read_text())
    try:
        if action == "generate":
            generate()
        else:
            {"versions": check_versions, "enroll": enroll, "join": join, "verify": verify, "audit": audit}[action](versions)
    except (OSError, RuntimeError, ValueError, subprocess.TimeoutExpired) as error:
        print(redact(str(error)), file=sys.stderr)
        sys.exit(1)
