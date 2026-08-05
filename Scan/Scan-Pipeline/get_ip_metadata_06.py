import socket
import sys
import json
import argparse
import ipaddress
import geoip2.database
import os
from pathlib import Path
import logging


def setup_logging(log_file: str) -> None:
    Path(log_file).parent.mkdir(parents=True, exist_ok=True)

    logger = logging.getLogger()
    logger.setLevel(logging.INFO)
    logger.handlers.clear()

    formatter = logging.Formatter(
        "%(asctime)s - %(levelname)s - %(message)s"
    )

    file_handler = logging.FileHandler(log_file, mode="a")
    file_handler.setLevel(logging.INFO)
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)

    console_handler = logging.StreamHandler()
    console_handler.setLevel(logging.INFO)
    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)
    
def reverse_dns(ip):
    try:
        hostname, aliases, _ = socket.gethostbyaddr(ip)
        return hostname
    except socket.herror:
        return None
    except Exception as e:
        return f"ERROR: {e}"

CLOUD_ASNS = {
    16509: "AWS",
    14618: "AWS",
    8075: "Azure",
    15169: "Google Cloud",
    396982: "Google Cloud",
    14061: "DigitalOcean",
    20473: "Vultr",
    63949: "Linode",
    16276: "OVH",
    24940: "Hetzner",
    13335: "Cloudflare",
    174: "Cogent",
    3356: "Lumen",
    6939: "Hurricane Electric",
}


def classify_cloud(asn, org):
    if asn in CLOUD_ASNS:
        return CLOUD_ASNS[asn]

    org = (org or "").lower()

    if "amazon" in org:
        return "AWS"
    if "microsoft" in org:
        return "Azure"
    if "google" in org:
        return "Google Cloud"
    if "digitalocean" in org:
        return "DigitalOcean"
    if "cloudflare" in org:
        return "Cloudflare"
    if "ovh" in org:
        return "OVH"
    if "hetzner" in org:
        return "Hetzner"
    if "linode" in org:
        return "Linode"
    if "vultr" in org or "choopa" in org:
        return "Vultr"

    return "Other"




def lookup_ip(ip):
    global asn_reader, country_reader
    """
    Returns metadata for a single IP address.
    """

    try:
        ipaddress.ip_address(ip)
    except ValueError:
        raise ValueError(f"Invalid IP: {ip}")

    result = {
        "ip": ip,
        "asn": None,
        "organization": None,
        "provider": None,
        "country": None,
        "country_code": None,
        "continent": None,
        "continent_code": None,
        "reverse_dns": reverse_dns(ip),
    }

    try:
        rec = asn_reader.asn(ip)
        result["asn"] = rec.autonomous_system_number
        result["organization"] = rec.autonomous_system_organization
        result["provider"] = classify_cloud(
            result["asn"],
            result["organization"],
        )
    except Exception:
        pass

    try:
        rec = country_reader.country(ip)
        result["country"] = rec.country.name
        result["country_code"] = rec.country.iso_code
        result["continent"] = rec.continent.name
        result["continent_code"] = rec.continent.code
    except Exception:
        pass

    return result

def get_ip_list(file_path):
    ip_list = []
    with open(file_path, 'r') as f:
        for line in f:
            try:
                    record = json.loads(line)
            except json.JSONDecodeError:
                            continue

            ip = record.get("ip")
            grpc_data = record.get("data", {}).get("grpc", {})
            attempts = grpc_data.get("result", {}).get("attempts", [])
            if not attempts:
                continue

            attempt = attempts[1] if len(attempts) == 2 else attempts[0]
            trailers = attempt.get('trailers', {}) or {}
            headers = attempt.get('headers', {}) or {}
            

            has_grpc_signal = any(k in headers for k in ["grpc-status", "grpc-message"]) or any(
                            k in trailers for k in ["grpc-status", "grpc-message"])

            if(has_grpc_signal and ip):
                ip_list.append(ip)
        return ip_list
    
    
def main():
    parser = argparse.ArgumentParser(
        description="Get metadata for IPs from a JSONL file containing gRPC scan results."
    )
    parser.add_argument("--base-path", help="Base path to the input JSONL file containing gRPC scan results.")
    parser.add_argument("--port", help="The port to analyze.")
    parser.add_argument("--asn-db", help="Path to the GeoLite2 ASN database.")
    parser.add_argument("--country-db", help="Path to the GeoLite2 Country database.")

    args = parser.parse_args()
    asn_reader = geoip2.database.Reader(args.asn_db)
    country_reader = geoip2.database.Reader(args.country_db)


    base_dir = args.base_path
    port = args.port
    log_path = os.path.join(base_dir, port)
    setup_logging(os.path.join(log_path, "ip_metadata.log"))
    
    modes = ["Plaintext", "TLS"]
    for mode in modes:
            if port=='8080' and mode =='Plaintext':
                logging.info(f"Skipping {mode} for port {port}, already done")
                continue
            metadata = {}
            file_path = f"{base_dir}/{port}/{mode}/{port}_final.jsonl"
            ip_list = get_ip_list(file_path)
            logging.info(f"Port: {port}, IPs with gRPC signal: {len(ip_list)}")
            for index,ip in enumerate(ip_list):
                if(index % 100 == 0):
                    print(f"Processing {index}/{len(ip_list)}: {ip}")
                metadata[ip] = lookup_ip(ip)
        
            output_path = os.path.join(
                base_dir,
                port,
                mode,
                f"{port}_ip_metadata.json"
            )

            with open(output_path, "w") as f:
                json.dump(metadata, f, indent=2)

            logging.info(f"Saved {len(metadata)} entries to {output_path}")
        
if __name__ == "__main__":
    main()