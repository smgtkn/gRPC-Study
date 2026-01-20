#!/usr/bin/env python3
from __future__ import annotations
import argparse
import json
from typing import Any, Dict, List, Optional, Tuple
from collections import defaultdict

from openai import OpenAI
from config import OPENAI_API_KEY

MODEL = "gpt-5-mini"

GENERIC_PREFIXES = (
    "grpc.reflection",
    "grpc.health",
)

GENERIC_EXACT = {
    "grpc.reflection.v1alpha.ServerReflection",
    "grpc.reflection.v1.ServerReflection",
    "grpc.health.v1.Health",
}

DEFAULT_CLUSTER_SEGMENTS = 4


def is_generic_service(name: str) -> bool:
    if name in GENERIC_EXACT:
        return True
    return any(name.startswith(p) for p in GENERIC_PREFIXES)


def dedupe(seq: List[str]) -> List[str]:
    seen = set()
    out = []
    for x in seq:
        if x not in seen:
            out.append(x)
            seen.add(x)
    return out


def cluster_by_prefix(services: List[str], segments: int = DEFAULT_CLUSTER_SEGMENTS) -> Dict[str, List[str]]:
    clusters: Dict[str, List[str]] = defaultdict(list)
    for s in services:
        parts = s.split(".")
        prefix = ".".join(parts[: min(segments, len(parts))])
        clusters[prefix].append(s)

    return {k: sorted(dedupe(v)) for k, v in clusters.items()}


def pick_non_generic_clusters(clusters: Dict[str, List[str]]) -> Dict[str, List[str]]:
    out = {}
    for prefix, svcs in clusters.items():
        non_generic = [s for s in svcs if not is_generic_service(s)]
        if non_generic:
            out[prefix] = non_generic
    return out


IDENTIFY_PROMPT = """You are identifying the product behind a gRPC API cluster.

Cluster prefix (namespace):
{prefix}

Services (fully-qualified):
{services_block}

Task:
1) Identify the most likely product/vendor/project that defines these services.
2) Find public proto definitions or SDK/source repos that contain BOTH:
   - `package <...>;`
   - `service <...> {{` for at least one service above
   Prefer official vendor repos; otherwise third-party mirrors.
3) Return a JSON object with these fields ONLY:
{{
  "product_name": string,
  "vendor_or_org": string|null,
  "type": "commercial"|"open_source"|"unknown",
  "evidence": [
    {{
      "kind": "proto_repo"|"sdk_repo"|"documentation",
      "source": string,
      "location": string,
      "matched": string
    }}
  ],
  "confidence_0_to_10": number,
  "notes": string,
  "alternate_candidates": [
    {{
      "product_name": string,
      "why": string
    }}
  ]
}}

Constraints:
- Do NOT guess. Require concrete evidence.
- If no public proto/SDK repo exists, say so explicitly and use documentation evidence instead (and lower confidence).
- Keep the output valid JSON only.
"""


def identify_with_openai(
    client: OpenAI,
    prefix: str,
    services: List[str],
    enable_web_search: bool,
) -> Dict[str, Any]:
    services_block = "\n".join(f"- {s}" for s in services)
    prompt = IDENTIFY_PROMPT.format(prefix=prefix, services_block=services_block)

    kwargs: Dict[str, Any] = {
        "model": MODEL,
        "input": prompt,
        "reasoning": {"effort": "low"},
    }
    if enable_web_search:
        kwargs["tools"] = [{"type": "web_search"}]

    resp = client.responses.create(**kwargs)
    text = (resp.output_text or "").strip()

    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return {
            "product_name": None,
            "vendor_or_org": None,
            "type": "unknown",
            "evidence": [],
            "confidence_0_to_10": 0,
            "notes": "Model did not return valid JSON.",
            "alternate_candidates": [],
            "raw_output": text,
        }


def extract_services_from_record(record: Dict[str, Any]) -> Tuple[Optional[str], Optional[int], List[str], str]:
    ip = record.get("ip")
    data = record.get("data", {})
    grpc = data.get("grpc", {})

    if grpc.get("status") != "success":
        return ip, None, [], f"grpc.status != success ({grpc.get('status')})"

    port = grpc.get("port")
    result = grpc.get("result", {})
    attempts = result.get("attempts", []) or []
    if not attempts:
        return ip, port, [], "no attempts"

    # Prefer successful attempt with services + grpc_status == 0
    best = None
    for a in attempts:
        if isinstance(a, dict) and "services" in a and str(a.get("grpc_status", "")) in ("0", "0.0"):
            best = a
            break
    if best is None:
        # fallback: any attempt that includes services
        for a in attempts:
            if isinstance(a, dict) and "services" in a:
                best = a
                break
    if best is None:
        a0 = attempts[0] if attempts else {}
        err = a0.get("error") if isinstance(a0, dict) else None
        return ip, port, [], f"no services in attempts (error={err})"

    services = best.get("services", [])
    if isinstance(services, str):
        services = [s.strip().strip('"') for s in services.split(",") if s.strip()]
    elif isinstance(services, list):
        services = [str(s).strip().strip('"') for s in services if str(s).strip()]
    else:
        services = []

    return ip, port, dedupe(services), "ok"


def jsonl_reader(path: str):
    with open(path, "r", encoding="utf-8") as f:
        for i, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            try:
                yield i, json.loads(line)
            except Exception:
                yield i, None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--in", dest="infile", required=True, help="Input JSONL scan file.")
    ap.add_argument("--out", required=True, help="Output JSON results file.")
    ap.add_argument("--segments", type=int, default=DEFAULT_CLUSTER_SEGMENTS)
    ap.add_argument("--web-search", action="store_true", help="Let the model use web_search.")
    ap.add_argument("--max-records", type=int, default=0, help="0 = no limit.")
    ap.add_argument("--cache", action="store_true", help="Cache cluster results by fingerprint.")
    ap.add_argument("--min-confidence", type=float, default=0.0, help="Only print product results above this confidence.")
    args = ap.parse_args()

    client = OpenAI(api_key=OPENAI_API_KEY)

    results: Dict[str, Any] = {
        "input_file": args.infile,
        "endpoints_processed": 0,
        "endpoints_with_services": 0,
        "endpoints": [],
    }

    cache: Dict[str, Dict[str, Any]] = {}

    for lineno, rec in jsonl_reader(args.infile):
        if args.max_records and results["endpoints_processed"] >= args.max_records:
            break

        results["endpoints_processed"] += 1

        if rec is None:
            results["endpoints"].append({"line": lineno, "error": "invalid json"})
            continue

        ip, port, services, reason = extract_services_from_record(rec)

        endpoint_out: Dict[str, Any] = {
            "line": lineno,
            "ip": ip,
            "port": port,
            "extraction_status": reason,
            "service_count": len(services),
            "clusters": [],
        }

        # Print extraction info
        if services:
            print(f"[{lineno}] ✅ {ip}:{port} extracted {len(services)} services", flush=True)
            results["endpoints_with_services"] += 1

            clusters = cluster_by_prefix(services, segments=args.segments)
            clusters = pick_non_generic_clusters(clusters)

            for prefix, svcs in clusters.items():
                fingerprint = prefix + "|" + "|".join(sorted(svcs))

                if args.cache and fingerprint in cache:
                    identification = cache[fingerprint]
                    cached = True
                else:
                    identification = identify_with_openai(
                        client=client,
                        prefix=prefix,
                        services=svcs,
                        enable_web_search=args.web_search,
                    )
                    cached = False
                    if args.cache:
                        cache[fingerprint] = identification

                endpoint_out["clusters"].append({
                    "prefix": prefix,
                    "services": svcs,
                    "identification": identification,
                    "cached": cached,
                })

                # Live print product identification
                product = identification.get("product_name")
                conf = identification.get("confidence_0_to_10", 0)

                if product and float(conf) >= args.min_confidence:
                    tag = "CACHED" if cached else "NEW"
                    print(f"    [{tag}] {prefix} -> {product} (confidence={conf})", flush=True)

        # else:
            # print(f"[{lineno}] ⚠️ {ip}:{port} no services ({reason})", flush=True)

        # ✅ Append ONCE per endpoint (fixed)
        results["endpoints"].append(endpoint_out)

    results["cache_entries"] = len(cache)

    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)

    print(f"\n✅ Wrote {args.out}", flush=True)
    print(f"Processed: {results['endpoints_processed']} endpoints", flush=True)
    print(f"With services: {results['endpoints_with_services']}", flush=True)
    if args.cache:
        print(f"Cache entries: {len(cache)}", flush=True)


if __name__ == "__main__":
    main()
