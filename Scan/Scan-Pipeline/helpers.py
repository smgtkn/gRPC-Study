import ipaddress
import json
# ============================================================
# Helpers
# ============================================================

def load_jsonl(path):
    """Yield valid JSON records from a JSONL file."""

    with path.open("r", encoding="utf-8") as f:
        for line_number, line in enumerate(f, start=1):
            line = line.strip()

            if not line:
                continue

            try:
                yield json.loads(line)

            except json.JSONDecodeError as e:
                print(
                    f"[WARN] Invalid JSON in {path} "
                    f"line {line_number}: {e}"
                )
                
def  has_grpc_signal(record):
    """
    Return True if any attempt contains either:
      - grpc_status, or
      - grpc_message
    """

    try:
        attempts = record["data"]["grpc"]["result"]["attempts"]
    except (KeyError, TypeError):
        return False

    if not attempts:
        return False

    for attempt in attempts:
        grpc_status = attempt.get("grpc_status")
        # grpc_message = attempt.get("grpc_message")
        if grpc_status is not None:
            return True

    return False


def get_cert_names(record):
    """Return DNS names associated with the leaf certificate."""
    try:
        cert = (
            record["data"]["grpc"]["result"]["tls_log"]["handshake_log"]
            ["server_certificates"]["certificate"]["parsed"]
        )
        return cert.get("names", [])
    except (KeyError, TypeError):
        return []
    
def get_dns_names(record):
    """Return only DNS names from the leaf certificate SAN extension."""
    try:
        cert = (
            record["data"]["grpc"]["result"]["tls_log"]["handshake_log"]
            ["server_certificates"]["certificate"]["parsed"]
        )

        return (
            cert.get("extensions", {})
                .get("subject_alt_name", {})
                .get("dns_names", [])
        )

    except (KeyError, TypeError):
        return []

def is_ip_address(name):
    try:
        ipaddress.ip_address(name)
        return True
    except ValueError:
        return False
    
    
def is_self_signed_cert(record):
    """
    Return True if the leaf TLS certificate is self-signed.
    """
    try:
        cert = (
            record["data"]["grpc"]["result"]["tls_log"]["handshake_log"]
            ["server_certificates"]["certificate"]["parsed"]
        )

        return cert.get("signature", {}).get("self_signed", False)

    except (KeyError, TypeError):
        return False
    
    
def get_leaf_cert(record):
    """Return parsed leaf certificate, or None."""
    try:
        return (
            record["data"]["grpc"]["result"]["tls_log"]["handshake_log"]
            ["server_certificates"]["certificate"]["parsed"]
        )
    except (KeyError, TypeError):
        return None


def get_cert_features(record):
    """
    Extract certificate features useful for clustering.
    """

    cert = get_leaf_cert(record)

    if not cert:
        return None

    dns_names = (
        cert.get("extensions", {})
            .get("subject_alt_name", {})
            .get("dns_names", [])
    )

    organizations = (
        cert.get("subject", {})
            .get("organization", [])
    )

    return {
        "dns_names": set(
            name.lower().rstrip(".")
            for name in dns_names
            if name
        ),

        "fingerprint": cert.get("fingerprint_sha256"),

        "organization": (
            organizations[0]
            if organizations else None
        ),

        "issuer_dn": cert.get("issuer_dn"),

        "self_signed": (
            cert.get("signature", {})
                .get("self_signed", False)
        ),
    }