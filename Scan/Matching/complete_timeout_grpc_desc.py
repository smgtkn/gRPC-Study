import json
import subprocess
import os
from pathlib import Path
from typing import Dict, Any, Optional
import logging

# Setup logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# User agent for gRPC requests
USER_AGENT = 'UMD-gRPC-Research (academic gRPC measurement; https://www.cs.umd.edu/~stekin/scan/; contact: baddatalab@umd.edu)'


def retry_grpc_describe(ip: str, port: int, service_name: str, use_tls: bool, timeout: int = 15) -> Dict[str, Any]:
    """
    Retry gRPC describe request for a specific service.
    
    Args:
        ip: Target IP address
        port: gRPC port
        service_name: Service to describe
        use_tls: Whether to use TLS
        timeout: Request timeout in seconds
        
    Returns:
        Dictionary with descriptor or error
    """
    address = f"{ip}:{port}"
    
    try:
        cmd = [
            "grpcurl",
            "-plaintext" if not use_tls else "--insecure",
            f"-max-time={timeout}",
            "-H", f"user-agent: {USER_AGENT}",
            address,
            "describe",
            service_name
        ]
        
        # Remove empty string from plaintext flag if not needed
        cmd = [c for c in cmd if c != ""]
        
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout + 2
        )
        
        if result.returncode == 0:
            return {"descriptor": result.stdout.strip()}
        else:
            error_msg = result.stderr.strip() if result.stderr else f"Exit code: {result.returncode}"
            return {"error": error_msg}
            
    except subprocess.TimeoutExpired:
        return {"error": f"Timeout after {timeout}s"}
    except Exception as e:
        return {"error": str(e)}
    
    
def process_jsonl_file(input_path: str, output_path: str, is_tls: bool, base_port: int, timeout: int = 15) -> tuple:
    """
    Process JSONL file and retry failed service descriptions.
    
    Args:
        input_path: Path to input JSONL file
        output_path: Path to output JSONL file
        is_tls: Whether this is TLS scan results
        base_port: Base port for gRPC connections
        timeout: Request timeout in seconds
        
    Returns:
        Tuple of (total_entries, entries_with_errors, successful_retries, failed_retries)
    """
    total_entries = 0
    entries_with_errors = 0
    successful_retries = 0
    failed_retries = 0
    
    # Create output directory if it doesn't exist
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    
    with open(input_path, 'r') as infile, open(output_path, 'w') as outfile:
        for line in infile:
            if not line.strip():
                continue
                
            total_entries += 1
            try:
                entry = json.loads(line)
                ip = entry.get('ip')
                
                # Navigate to service_descriptions
                try:
                    attempt_index = 1 if 'attempts' in entry['data']['grpc']['result'] and len(entry['data']['grpc']['result']['attempts']) == 2 else 0
                    service_descriptions = entry['data']['grpc']['result']['attempts'][attempt_index].get('service_descriptions', {})
                except (KeyError, IndexError, TypeError):
                    # If structure doesn't exist, continue
                    continue
                
                # Check for errors in service_descriptions
                has_errors = False
                services_with_errors = []
                
                for service_name, desc_data in service_descriptions.items():
                    if isinstance(desc_data, dict) and 'error' in desc_data:
                        has_errors = True
                        services_with_errors.append(service_name)
                
                if has_errors:
                    entries_with_errors += 1
                    logger.info(f"Entry {total_entries}: {ip} has {len(services_with_errors)} services with errors")
                    
                    
                    for service_name in services_with_errors:
                        result = retry_grpc_describe(ip, base_port, service_name, is_tls, timeout)
                        
                        if 'descriptor' in result:
                            service_descriptions[service_name] = result
                            successful_retries += 1
                            logger.debug(f"  ✓ {service_name}: Retry successful")
                        else:
                            failed_retries += 1
                            logger.debug(f"  ✗ {service_name}: {result['error']}")
                
                    # Write entry to output file
                    outfile.write(json.dumps(entry) + '\n')
                
            except json.JSONDecodeError as e:
                logger.warning(f"Entry {total_entries}: Invalid JSON - {e}")
                continue
            except Exception as e:
                logger.error(f"Entry {total_entries}: Error processing - {e}")
                continue
    
    return total_entries, entries_with_errors, successful_retries, failed_retries



# MAIN EXECUTION
# Define paths
base_port = 7233
base_path = f"/mnt/volume_sfo2_01/Results/gRPC-Results/Internet-Scale/{base_port}"
plaintext_dir = os.path.join(base_path, "Plaintext")
tls_dir = os.path.join(base_path, "TLS")
timeout = 15 # Timeout for retries in seconds

input_plaintext = os.path.join(plaintext_dir, f"{base_port}.jsonl")
input_tls = os.path.join(tls_dir, f"{base_port}.jsonl")

output_plaintext = os.path.join(plaintext_dir, f"{base_port}_describe_again.jsonl")
output_tls = os.path.join(tls_dir, f"{base_port}_describe_again.jsonl")

print("=" * 80)
print("Processing gRPC JSONL files to retry failed service descriptions")
print("=" * 80)

# Process Plaintext
print(f"\n[1/2] Processing Plaintext: {input_plaintext}")
if os.path.exists(input_plaintext):
    total, with_errors, success, failed = process_jsonl_file(input_plaintext, output_plaintext, is_tls=False, base_port=base_port, timeout=timeout)
    print(f"  Total entries:         {total}")
    print(f"  Entries with errors:   {with_errors}")
    print(f"  Successful per-serviceretries:    {success}")
    print(f"  Failed per-service retries:        {failed}")
    print(f"  Output saved to:       {output_plaintext}")
else:
    print(f"  ERROR: File not found - {input_plaintext}")

# Process TLS
print(f"\n[2/2] Processing TLS: {input_tls}")
if os.path.exists(input_tls):
    total, with_errors, success, failed = process_jsonl_file(input_tls, output_tls, is_tls=True, base_port=base_port, timeout=timeout)
    print(f"  Total entries:         {total}")
    print(f"  Entries with errors:   {with_errors}")
    print(f"  Successful per-service retries:    {success}")
    print(f"  Failed per-service retries:        {failed}")
    print(f"  Output saved to:       {output_tls}")
else:
    print(f"  ERROR: File not found - {input_tls}")

print("\n" + "=" * 80)
print("Processing completed!")
print("=" * 80)