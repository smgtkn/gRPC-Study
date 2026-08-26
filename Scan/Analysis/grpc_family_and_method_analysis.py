#!/usr/bin/env python3
"""Generate the two paper tables from reflection and fingerprint-match files."""

import argparse
import collections
import json
import re
from pathlib import Path


# Analysis scope and the 19 application/API fingerprints used in the paper.
PORTS = {80, 443, 8080, 8081, 8443, 9090, 50051, 50052}

NAMES = {
    "argocd": "Argo CD",
    "authzed-spicedb": "Authzed SpiceDB",
    "barefoot-runtime-interface": "Barefoot Runtime Interface",
    "bytebase": "Bytebase",
    "chirpstack": "ChirpStack",
    "cilium": "Cilium",
    "coralogix": "Coralogix",
    "discopanel": "Discopanel",
    "envoy-data-plane": "Envoy Data Plane API",
    "gnmi-unknown": "gNMI (implementation unknown)",
    "gnoi-unknown": "gNOI (implementation unknown)",
    "nvidia-riva": "NVIDIA Riva",
    "openfga": "OpenFGA",
    "redpanda": "Redpanda",
    "rocketmq": "Apache RocketMQ",
    "sonic": "SONiC",
    "temporal": "Temporal",
    "thanos": "Thanos",
    "zitadel": "ZITADEL",
}

# This is the manual family classification. Entries can occur in two families.
FAMILIES = {
    "argocd": ("Workflow orchestration",),
    "authzed-spicedb": ("Identity and access management",),
    "barefoot-runtime-interface": ("Network/device management",),
    "bytebase": ("Workflow orchestration", "Application/datastore administration"),
    "chirpstack": ("Network/device management",),
    "cilium": ("Network/device management", "Observability"),
    "coralogix": ("Observability",),
    "discopanel": ("File/package/OS management", "Application/datastore administration"),
    "envoy-data-plane": ("Messaging/data plane",),
    "gnmi-unknown": ("Network/device management",),
    "gnoi-unknown": ("Network/device management", "File/package/OS management"),
    "nvidia-riva": ("AI inference",),
    "openfga": ("Identity and access management",),
    "redpanda": ("Messaging/data plane",),
    "rocketmq": ("Messaging/data plane",),
    "sonic": ("Network/device management", "File/package/OS management"),
    "temporal": ("Workflow orchestration",),
    "thanos": ("Observability",),
    "zitadel": ("Identity and access management",),
}

# Method classification. Read/write/control use the first CamelCase token.
# Admin/security/messaging use tokens from the service and all its methods.
READ = set("get list query describe check watch search lookup resolve status health metrics read fetch receive download export validate find inspect monitor".split())
WRITE = set("create update delete remove add set put patch replace enable disable activate deactivate lock unlock grant revoke assign unassign register unregister start stop restart pause resume send ack nack publish enqueue flush clear reset generate rotate import upload apply deploy cancel commit rollback issue forward trigger".split())
CONTROL = set("start stop restart pause resume run execute trigger deploy rollback commit cancel flush reset activate deactivate enable disable".split())
SECURITY = set("auth authorization authentication security secret key password credential token user role permission policy acl certificate cert license signup session oidc saml idp mfa totp webkey".split())
MESSAGING = set("rocketmq kafka message messaging topic queue producer consumer publish subscribe send receive ack nack".split())
ADMIN = set("admin internal unsafe management system instance namespace".split())
CAPABILITIES = ("admin", "security", "read", "write", "control", "messaging")

CATEGORY_LINES = {
    "Network/device management": ("Network/device", "management"),
    "Messaging/data plane": ("Messaging/data", "plane"),
    "Identity and access management": ("Identity and access", "management"),
    "File/package/OS management": ("File/package/OS", "management"),
    "Workflow orchestration": ("Workflow", "orchestration"),
    "Application/datastore administration": ("Application/", "datastore", "administration"),
}

RPC_RE = re.compile(
    r"\brpc\s+(?P<name>[A-Za-z_]\w*)\s*\([^)]*\)\s*returns\s*\([^)]*\)",
    re.MULTILINE,
)
COMPACT_RPC_RE = re.compile(
    r"(?m)^\s*(?P<service>[A-Za-z_]\w*)\.(?P<name>[A-Za-z_]\w*)\s*"
    r"\([^)]*\)\s*returns\s*\([^)]*\)"
)
TOKEN_RE = re.compile(r"[A-Za-z][A-Za-z0-9]*")


def port_from_path(path):
    for part in reversed(path.parts):
        if part.isdigit():
            return int(part)


def reflection_files(root):
    files = []
    dirs = sorted(
        (p for p in root.rglob("*") if p.is_dir() and p.name in {"Plaintext", "TLS"} and port_from_path(p) is not None),
        key=lambda p: (port_from_path(p), p.name, str(p)),
    )
    for directory in dirs:
        for pattern in ("*_combined.jsonl", "*_final.jsonl", "*_filtered.jsonl", "*_describe_again.jsonl"):
            candidates = sorted(p for p in directory.glob(pattern) if p.stat().st_size)
            if candidates:
                files.extend(candidates)
                break
    return files


def match_files(root):
    return sorted(
        (p for p in root.rglob("*_matched_results.jsonl") if p.stat().st_size),
        key=lambda p: (port_from_path(p), "TLS" not in p.parts, str(p)),
    )


def endpoint(host, port, tls):
    mode = "tls" if tls else "plaintext" if tls is False else "unknown"
    return f"{host}:{port}:{mode}"


def support_service(name):
    return name.startswith(("grpc.reflection.", "grpc.health.", "grpc.channelz."))


def method_names(service, descriptor):
    names = {match.group("name") for match in RPC_RE.finditer(descriptor or "")}
    short_service = service.rsplit(".", 1)[-1]
    names.update(
        match.group("name")
        for match in COMPACT_RPC_RE.finditer(descriptor or "")
        if match.group("service") == short_service
    )
    return names


def camel_tokens(value):
    tokens = []
    for word in re.split(r"[^A-Za-z0-9]+", value):
        tokens += re.findall(r"[A-Z]+(?=[A-Z][a-z]|\d|$)|[A-Z]?[a-z]+|\d+", word)
    return [token.lower() for token in tokens]


def all_tokens(*values):
    tokens = set()
    for value in values:
        tokens.update(camel_tokens(value))
        tokens.update(token.lower() for token in TOKEN_RE.findall(value))
    return tokens


def classify_service(service, methods):
    if not methods:
        return set()
    tokens = all_tokens(service, " ".join(methods))
    prefixes = {camel_tokens(method)[0] for method in methods if camel_tokens(method)}
    read = bool(prefixes & READ)
    write = bool(prefixes & WRITE)
    control = bool(prefixes & CONTROL)
    security = bool(tokens & SECURITY)
    admin = bool(tokens & ADMIN) or "unsafe" in tokens or (security and (write or control))
    return {
        name
        for name, present in {
            "admin": admin,
            "security": security,
            "read": read,
            "write": write,
            "control": control,
            "messaging": bool(tokens & MESSAGING),
        }.items()
        if present
    }


def read_reflections(root):
    endpoint_services = collections.defaultdict(set)
    service_methods = collections.defaultdict(set)
    for path in reflection_files(root):
        print(f"reading {path}")
        with path.open(encoding="utf-8", errors="replace") as handle:
            for line in handle:
                if '"services"' not in line:
                    continue
                try:
                    record = json.loads(line)
                except json.JSONDecodeError:
                    continue
                grpc = record.get("data", {}).get("grpc", {})
                result = grpc.get("result") or {}
                port = result.get("port") or grpc.get("port") or port_from_path(path)
                tls = result.get("use_tls")
                for attempt in result.get("attempts") or []:
                    services = attempt.get("services") or []
                    if not services:
                        continue
                    ep = endpoint(str(record.get("ip", "")), port, tls)
                    descriptions = attempt.get("service_descriptions") or {}
                    for service in services:
                        endpoint_services[ep].add(service)
                        service_methods[service].update(
                            method_names(service, (descriptions.get(service) or {}).get("descriptor", ""))
                        )
    return endpoint_services, service_methods


def service_belongs_to_profile(profile, service):
    if profile == "barefoot-runtime-interface":
        return service == "bfrt_proto.BfRuntime"
    if profile == "envoy-data-plane":
        return service.startswith("envoy.")
    if profile == "gnmi-unknown":
        return service == "gnmi.gNMI"
    if profile == "gnoi-unknown":
        return service.startswith("gnoi.")
    return True


def collect_profiles(root, endpoint_services, service_methods):
    profiles = {
        profile: {
            "endpoints": set(),
            "services": set(),
            "endpoint_services": collections.defaultdict(set),
        }
        for profile in NAMES
    }
    fully_fingerprinted = set()
    for path in match_files(root):
        port = port_from_path(path)
        if port not in PORTS:
            continue
        for record in json.loads(path.read_text(encoding="utf-8")):
            try:
                if float(record.get("total_ip_coverage")) != 1:
                    continue
            except (TypeError, ValueError):
                continue
            host = str(record.get("ip", ""))
            tls = record.get("is_tls")
            if tls not in (True, False):
                tls = True if "TLS" in path.parts else False if "Plaintext" in path.parts else None
            observed = endpoint_services.get(endpoint(host, port, tls))
            if observed is None:
                continue
            ip_port = f"{host}:{port}"
            fully_fingerprinted.add(ip_port)
            application_services = {
                service for service in observed if service in service_methods and not support_service(service)
            }
            for match in record.get("matches") or []:
                profile = str(match.get("product", "")).strip()
                if profile not in profiles:
                    continue
                unmatched = {str(service) for service in match.get("unmatched_services") or []}
                matched = {
                    service
                    for service in application_services - unmatched
                    if service_belongs_to_profile(profile, service)
                }
                if not matched:
                    continue
                profiles[profile]["endpoints"].add(ip_port)
                profiles[profile]["services"].update(matched)
                profiles[profile]["endpoint_services"][ip_port].update(matched)
    return profiles, fully_fingerprinted


def profile_rows(profiles, service_methods):
    service_caps = {
        service: classify_service(service, methods)
        for service, methods in service_methods.items()
    }
    rows = []
    for profile, data in profiles.items():
        if not data["endpoints"]:
            continue
        capability_endpoints = {name: set() for name in CAPABILITIES}
        for ep, services in data["endpoint_services"].items():
            for service in services:
                for capability in service_caps[service]:
                    capability_endpoints[capability].add(ep)
        rows.append(
            {
                "profile": profile,
                "application": NAMES[profile],
                "endpoints": data["endpoints"],
                "services": data["services"],
                "capability_endpoints": capability_endpoints,
                "method_count": sum(len(service_methods[s]) for s in data["services"]),
            }
        )
    return rows, service_caps


def aggregate_rows(rows, label):
    endpoints = set().union(*(row["endpoints"] for row in rows))
    services = set().union(*(row["services"] for row in rows))
    capability_endpoints = {
        name: set().union(*(row["capability_endpoints"][name] for row in rows))
        for name in CAPABILITIES
    }
    return {
        "application": label,
        "endpoints": endpoints,
        "services": services,
        "capability_endpoints": capability_endpoints,
    }


def latex_escape(value):
    replacements = {"\\": r"\textbackslash{}", "&": r"\&", "%": r"\%", "$": r"\$", "#": r"\#", "_": r"\_", "{": r"\{", "}": r"\}", "~": r"\textasciitilde{}", "^": r"\textasciicircum{}"}
    return "".join(replacements.get(char, char) for char in str(value))


def count(value):
    return f"{value:,}"


def render_method_table(rows, service_methods):
    ranked = sorted(
        rows,
        key=lambda row: (len(row["endpoints"]), len(row["services"]), row["method_count"], row["application"]),
        reverse=True,
    )
    body = ranked[:10]
    if len(ranked) > 10:
        other = aggregate_rows(ranked[10:], "Others")
        other["method_count"] = sum(len(service_methods[s]) for s in other["services"])
        body.append(other)
    total = aggregate_rows(rows, "Total")
    total["method_count"] = sum(len(service_methods[s]) for s in total["services"])

    lines = [
        "% Generated by generate_grpc_tables.py.",
        "% Counts describe reflected schemas; they do not establish unauthenticated RPC invocation.",
        r"\begin{table*}[t]",
        r"\centering",
        r"\begin{tabular}{lrrrrrrrrr}",
        r"\toprule",
        r" & \multicolumn{3}{c}{Reflected API} & \multicolumn{6}{c}{Endpoints by function} \\",
        r"\cmidrule(lr){2-4}\cmidrule(lr){5-10}",
        r"Application/API & Endpoints & Services & Methods & Admin & Security & Read & Write & Control & Messaging \\",
        r"\midrule",
    ]
    for index, row in enumerate(body):
        if index % 2:
            lines.append(r"\rowcolor[HTML]{E0E0E0}")
        values = [
            latex_escape(row["application"]),
            count(len(row["endpoints"])),
            count(len(row["services"])),
            count(row["method_count"]),
        ] + [count(len(row["capability_endpoints"][name])) for name in CAPABILITIES]
        lines.append(" & ".join(values) + " \\\\")

    values = [
        r"\textbf{Total}",
        rf"\textbf{{{count(len(total['endpoints']))}}}",
        rf"\textbf{{{count(len(total['services']))}}}",
        rf"\textbf{{{count(total['method_count'])}}}",
    ] + [rf"\textbf{{{count(len(total['capability_endpoints'][name]))}}}" for name in CAPABILITIES]
    lines += [
        r"\midrule",
        " & ".join(values) + r" \\",
        r"\bottomrule",
        r"\end{tabular}",
        r"\label{tab:method-types}",
        r"\end{table*}",
        "",
    ]
    return "\n".join(lines), total


def family_rows(rows, service_methods):
    data = collections.defaultdict(
        lambda: {
            "endpoints": set(),
            "profiles": set(),
            "services": set(),
            "profile_endpoints": collections.defaultdict(set),
        }
    )
    for row in rows:
        for family in FAMILIES[row["profile"]]:
            item = data[family]
            item["endpoints"].update(row["endpoints"])
            item["profiles"].add(row["application"])
            item["services"].update(row["services"])
            item["profile_endpoints"][row["application"]].update(row["endpoints"])
    output = []
    for family, item in data.items():
        examples = sorted(
            item["profile_endpoints"],
            key=lambda name: (len(item["profile_endpoints"][name]), name),
            reverse=True,
        )[:2]
        output.append(
            {
                "family": family,
                "endpoints": len(item["endpoints"]),
                "applications": len(item["profiles"]),
                "services": len(item["services"]),
                "methods": sum(len(service_methods[s]) for s in item["services"]),
                "examples": examples,
            }
        )
    return sorted(output, key=lambda row: (-row["endpoints"], row["family"]))


def render_family_table(rows):
    lines = [
        "% Generated by generate_grpc_tables.py.",
        "% Family membership is manually reviewed and can overlap.",
        r"\begin{table}[t]",
        r"\centering",
        r"\setlength{\tabcolsep}{2pt}",
        r"\begin{tabular}{@{}p{0.32\columnwidth}r r p{0.33\columnwidth}@{}}",
        r"\toprule",
        r"\textbf{Category} & \textbf{Endpoints} & \textbf{A/S/M} & \textbf{Examples} \\",
        r"\midrule",
    ]
    for index, row in enumerate(rows):
        if index % 2:
            lines.append(r"\rowcolor[HTML]{E0E0E0}")
        family = r"\newline ".join(CATEGORY_LINES.get(row["family"], (row["family"],)))
        examples = r";\newline ".join(row["examples"])
        asm = f"{count(row['applications'])}/{count(row['services'])}/{count(row['methods'])}"
        lines.append(f"{family} & {count(row['endpoints'])} & {asm} & {examples}" + r" \\")
    lines += [
        r"\bottomrule",
        r"\end{tabular}",
        r"\label{tab:exposure-categories}",
        r"\end{table}",
        "",
    ]
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("data", type=Path, help="root of the decompressed scan data")
    parser.add_argument("--output", type=Path, default=Path("tables"))
    args = parser.parse_args()

    endpoint_services, service_methods = read_reflections(args.data)
    profiles, fully_fingerprinted = collect_profiles(
        args.data, endpoint_services, service_methods
    )
    rows, service_caps = profile_rows(profiles, service_methods)
    method_table, total = render_method_table(rows, service_methods)
    families = family_rows(rows, service_methods)

    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "method_types_table.tex").write_text(method_table, encoding="utf-8")
    (args.output / "exposure_categories_table.tex").write_text(
        render_family_table(families), encoding="utf-8"
    )

    classified_methods = sum(
        len(service_methods[s]) for s in total["services"] if service_caps[s]
    )
    print(f"fully fingerprinted endpoints: {len(fully_fingerprinted):,}")
    print(f"selected endpoints: {len(total['endpoints']):,}")
    print(f"classified methods: {classified_methods:,}/{total['method_count']:,}")
    print(f"tables written to: {args.output}")


if __name__ == "__main__":
    main()