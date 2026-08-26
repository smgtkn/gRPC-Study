import ipaddress
import json
from pathlib import Path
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
                
# def  has_grpc_signal(record):
#     """
#     Return True if any attempt contains either:
#       - grpc_status, or
#       - grpc_message
#     """

#     try:
#         attempts = record["data"]["grpc"]["result"]["attempts"]
#     except (KeyError, TypeError):
#         return False

#     if not attempts:
#         return False

#     for attempt in attempts:
#         grpc_status = attempt.get("grpc_status")
#         # grpc_message = attempt.get("grpc_message")
#         if grpc_status is not None:
#             return True

#     return False

def has_grpc_signal(record):
    attempts = (
        record
        .get("data", {})
        .get("grpc", {})
        .get("result", {})
        .get("attempts", [])
    )

    for attempt in attempts:
        grpc_status = attempt.get("grpc_status")
        headers = attempt.get("headers", {}) or {}
        trailers = attempt.get("trailers", {}) or {}

        content_types = (
            headers.get("content-type", [])
            + trailers.get("content-type", [])
        )

        has_grpc_content_type = any(
            ct.lower().startswith("application/grpc")
            for ct in content_types
        )

        has_grpc_status = (
            grpc_status is not None
        )

        # Require gRPC framing/content-type plus a gRPC status
        if has_grpc_content_type and has_grpc_status:
            return True

    return False


def load_json_list(path):
    path = Path(path)

    with path.open("r", encoding="utf-8") as f:
        data = json.load(f)

    if not isinstance(data, list):
        raise ValueError(
            f"Expected a JSON list, got {type(data).__name__}"
        )

    return data 

def get_endpoint_grpc_status(record):
    """
    Return one gRPC status per endpoint.

    Rule:
    - If there are 2 attempts, prefer the second attempt.
    - If the second attempt has grpc_status == -1 or no status,
      fall back to the first attempt.
    - If there is only 1 attempt, use its status.
    """

    attempts = (
        record
        .get("data", {})
        .get("grpc", {})
        .get("result", {})
        .get("attempts", [])
    )

    if not attempts:
        return None

    # Only one attempt
    if len(attempts) == 1:
        status = attempts[0].get("grpc_status")

        if status is None:
            return None

        return int(status)

    # Two or more attempts:
    # Prefer the second attempt
    second_status = attempts[1].get("grpc_status")

    if second_status is not None:
        return int(second_status)

    # Second attempt unusable -> fall back to first
    first_status = attempts[0].get("grpc_status")

    if first_status is not None :
        return int(first_status)

    return None




def get_leaf_cert(record):
    """Return parsed leaf certificate, or None."""
    try:
        return (
            record["data"]["grpc"]["result"]["tls_log"]["handshake_log"]
            ["server_certificates"]["certificate"]["parsed"]
        )
    except (KeyError, TypeError):
        return None
