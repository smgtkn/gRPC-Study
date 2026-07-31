import argparse
import glob
import json
import os 
import re
import logging
from pathlib import Path
from statistics import mode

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


RPC_RE = re.compile(r"\.\s*([A-Za-z0-9_]+)\s*\(")

IGNORED_SERVICES = {
    "grpc.health.v1.Health",
    "grpc.reflection.v1.ServerReflection",
    "grpc.reflection.v1alpha.ServerReflection",
    "grpc.channelz.v1.Channelz",
    "grpc.health.v1.Health"
}
def load_dictionary(path): 
    products = json.load(open(path)) 
    index = {} 
    for product in products: 
        services = {} 
        for svc, rpcs in product["signature"].items(): 
            services[svc] = set(rpcs) 
            index[product["product"]] = services
    return index

def match_products(ip_services, grpc_dict):
    total_matched_services = set()
    matches = []
    

    total_ip_services = len(ip_services)

    for product, product_services in grpc_dict.items():

        matched = {}

        for svc, ip_rpcs in ip_services.items():

            if svc not in product_services:
                continue

            product_rpcs = product_services[svc]

            if ip_rpcs.issubset(product_rpcs):
                matched[svc] = sorted(ip_rpcs)
            else:
                matched[f"{svc}_unmatched_rpcs"] = ip_rpcs - product_rpcs

        if not matched:
            continue

        matched_services = len(matched) - sum(1 for k in matched if k.endswith("_unmatched_rpcs"))
        total_matched_services |= set(k for k in matched if not k.endswith("_unmatched_rpcs"))

        matches.append({
            "product": product,
            "ip_services": total_ip_services,
            "product_services": len(product_services),
            "ip_coverage": matched_services / total_ip_services,
            "product_coverage": matched_services / len(product_services),
            "unmatched_services": list(set(ip_services.keys()) - set(matched.keys())),
            "unmatched_rpcs": str({k: v for k, v in matched.items() if k.endswith("_unmatched_rpcs")}),
            
        })
    # sorting is important when sending the product-specific requests, as we want to prioritize the products with the highest coverage
    matches.sort(
        key=lambda x: (
            x["ip_coverage"],
            x["product_coverage"],

        ),
        reverse=True,
    )
    total_ip_coverage = len(total_matched_services) / total_ip_services if total_ip_services > 0 else 0

    return matches, total_ip_coverage


def parse_reflection(descs):

    services = {}

    for svc, info in descs.items():

        if svc in IGNORED_SERVICES:
            continue

        descriptor = info.get("descriptor", "")

        rpcs = set(RPC_RE.findall(descriptor))

        services[svc] = rpcs

    return services


def parse_files(file_path, grpc_dict):

    results = []

    with open(file_path) as f:

            for line in f:

                try:
                    record = json.loads(line)
                except:
                    continue

                ip = record["ip"]

                attempts = (
                    record.get("data", {})
                          .get("grpc", {})
                          .get("result", {})
                          .get("attempts", [])
                )

                if not attempts:
                    continue

                attempt = (
                    attempts[1]
                    if len(attempts) == 2
                    else attempts[0]
                )

                descs = attempt.get(
                    "service_descriptions",
                    {},
                )


                if not descs:
                    continue


                parsed = parse_reflection(descs)

                matches, ip_coverage = match_products(
                    parsed,
                    grpc_dict,
                )
                
                result = {
                        "ip": ip,
                        "matches": matches,
                        "total_ip_coverage": ip_coverage,
                    }

                        
                results.append(result)
    return results


def main():
    
    parser = argparse.ArgumentParser(
        description="Match gRPC service descriptions to known products"
    )

    parser.add_argument("--base-path", required=True, help="Path to the input JSONL file containing gRPC scan results (_final.jsonl)")
    parser.add_argument("--grpc-dict", required=True, help="Path to the gRPC dictionary JSON file")
    parser.add_argument("--port", required = True, help = "Port number to filter the input file")
    
    
    args = parser.parse_args()
    

    
    grpc_dict = load_dictionary(
        args.grpc_dict
    )
    
    base_path = os.path.join(args.base_path, args.port)
    setup_logging(os.path.join(base_path, "matching.log"))
    
    for mode in ["Plaintext", "TLS"]:
    
        mode_path = os.path.join(base_path, mode)
        input_path = os.path.join(mode_path, f"{args.port}_final.jsonl")
        results = parse_files(input_path, grpc_dict)
        output_file = os.path.join(mode_path, f"{args.port}_matched_results.jsonl")
        logging.info(f"Processing {args.port} on {mode} mode with {len(results)} results")
        logging.info(f"Total IPs Processed: {len(results)}")
        logging.info(f"Total IPs with no matches: {sum(1 for r in results if not r['matches'])}")
        logging.info(f"Total perfect matches: {sum(1 for r in results if r['total_ip_coverage'] == 1.0)}")
        logging.info(f"Total mostly matched IPs: {sum(1 for r in results if r['total_ip_coverage'] >= 0.8 )}")
        logging.info(f"Total partially matched IPs: {sum(1 for r in results if 0.5 <= r['total_ip_coverage'])}")
        for result in results:
            result['is_tls'] = (mode == "TLS")
        with open(output_file, "w") as f:
                json.dump(results, f, indent=4)
    

if __name__ == "__main__":
    main()
    

    