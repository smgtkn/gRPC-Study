import os
import json
import time
import time



def endpoint_key(row):
    grpc = row.get("data", {}).get("grpc", {})
    result = grpc.get("result", {})
    return (
        row.get("ip"),
        grpc.get("port"),
        result.get("use_tls"),
        result.get("scheme"),
    )


def is_bad_value(v):
    if v is None:
        return True
    if isinstance(v, str):
        s = v.lower()
        return "timeout" in s or "read frame failed" in s or "error" in s
    if isinstance(v, dict):
        err = str(v.get("error", "")).lower()
        return "timeout" in err or "read frame failed" in err or "error" in err
    return False


def merge_attempt(base_attempt, retry_attempt):
    merged = dict(base_attempt)

    base_services = set(base_attempt.get("services", []))
    retry_services = set(retry_attempt.get("services", []))
    merged["services"] = sorted(base_services | retry_services)

    base_desc = base_attempt.get("service_descriptions", {}) or {}
    retry_desc = retry_attempt.get("service_descriptions", {}) or {}

    out_desc = dict(base_desc)
    for svc, retry_val in retry_desc.items():
        base_val = out_desc.get(svc)
        if svc not in out_desc or is_bad_value(base_val):
            out_desc[svc] = retry_val

    merged["service_descriptions"] = out_desc
    return merged


def merge_rows(base_row, retry_row):
    merged = dict(base_row)

    base_grpc = merged.setdefault("data", {}).setdefault("grpc", {})
    retry_grpc = retry_row.get("data", {}).get("grpc", {})

    base_result = base_grpc.setdefault("result", {})
    retry_result = retry_grpc.get("result", {})

    base_attempts = base_result.get("attempts", [])
    retry_attempts = retry_result.get("attempts", [])

    if not base_attempts:
        base_result["attempts"] = retry_attempts
        return merged

    if not retry_attempts:
        return merged

    n = max(len(base_attempts), len(retry_attempts))
    merged_attempts = []

    for i in range(n):
        if i < len(base_attempts) and i < len(retry_attempts):
            merged_attempts.append(merge_attempt(base_attempts[i], retry_attempts[i]))
        elif i < len(base_attempts):
            merged_attempts.append(base_attempts[i])
        else:
            merged_attempts.append(retry_attempts[i])

    base_result["attempts"] = merged_attempts
    return merged


def main(input_plaintext, input_retry, output_combined):
    # Load only retry file into memory
    retry_map = {}
    with open(input_retry, "r") as f:
        for line in f:
            if not line.strip():
                continue
            row = json.loads(line)
            retry_map[endpoint_key(row)] = row

    updated = 0
    written = 0
    seen = set()

    with open(input_plaintext, "r") as fin, open(output_combined, "w") as fout:
        for line in fin:
            if not line.strip():
                continue
            row = json.loads(line)
            k = endpoint_key(row)
            seen.add(k)

            if k in retry_map:
                row = merge_rows(row, retry_map[k])
                updated += 1

            fout.write(json.dumps(row) + "\n")
            written += 1

        # append retry-only rows
        for k, row in retry_map.items():
            if k not in seen:
                fout.write(json.dumps(row) + "\n")
                written += 1

    print(f"Wrote {written} rows to {output_combined}")
    print(f"Updated {updated} rows from retry file")
    print(f"Added {written - len(seen)} new retry-only rows")
    del retry_map
    import gc
    gc.collect()
    
if __name__ == "__main__":
    start_time = time.time()
    
    ports = [8081, 80, 7233]
    for base_port in ports:

        base_path = f"/mnt/volume_sfo2_01/Results/gRPC-Results/Internet-Scale/{base_port}"
        base_dir = os.path.join(base_path, "Plaintext")

        input_plaintext = os.path.join(base_dir, f"{base_port}_filtered.jsonl")
        input_retry = os.path.join(base_dir, f"{base_port}_describe_again.jsonl")
        output_combined = os.path.join(base_dir, f"{base_port}_combined.jsonl")
        print("=" * 80)
        print(f"Combining results for port {base_port} Plaintext")
        
        main(input_plaintext, input_retry, output_combined)
        
   
        print(f"Results are written to {output_combined} in { (time.time() - start_time) / 60:.2f} minutes")

        base_path = f"/mnt/volume_sfo2_01/Results/gRPC-Results/Internet-Scale/{base_port}"
        base_dir = os.path.join(base_path, "TLS")

        input_plaintext = os.path.join(base_dir, f"{base_port}_filtered.jsonl")
        input_retry = os.path.join(base_dir, f"{base_port}_describe_again.jsonl")
        output_combined = os.path.join(base_dir, f"{base_port}_combined.jsonl")
        
        print(f"Combining results for port {base_port} TLS")

        main(input_plaintext, input_retry, output_combined)
        
        print(f"Results are written to {output_combined} in { (time.time() - start_time) / 60:.2f} minutes")