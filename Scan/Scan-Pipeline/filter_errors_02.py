import json
import logging
import os
from pathlib import Path
import argparse


# Filters the errors in {port}.jsonl files (zgrab output) to remove rows that have only one attempt and that attempt has an error, but no real gRPC info. 
# This is just to avoid long file sizes, does not perform a conservative filtering. 
# outputs: {port}_filtered.jsonl files in the same directory as the input files.


### EXAMPLE USAGE:
# python3 filter_errors.py \
#   --port 15010 \
#   --base-path /mnt/volume_sfo2_01/Results/gRPC-Results/Internet-Scale/ \

def setup_logging(log_file):
    Path(log_file).parent.mkdir(parents=True, exist_ok=True)

    logging.basicConfig(
        filename=log_file,
        filemode="a",
        level=logging.INFO,
        format="%(asctime)s - %(levelname)s - %(message)s",
    )

    console = logging.StreamHandler()
    console.setLevel(logging.INFO)
    console.setFormatter(
        logging.Formatter("%(asctime)s - %(levelname)s - %(message)s")
    )

    logging.getLogger().addHandler(console)



def filter_grpc_results(input_file, output_file):
    row_count = 0
    error_row_count = 0
    kept_count = 0
    pure_error_rows = 0
    
    logging.info("Filtering input file: %s", input_file)
    logging.info("Writing output file: %s", output_file)
    
    if not os.path.exists(input_file):
        logging.error("Input file not found: %s", input_file)
        return
  
    with open(input_file, "r") as fin, open(output_file, "w") as fout:
        for line in fin:
            if not line.strip():
                continue

            row = json.loads(line)
            row_count += 1

            attempts = row.get('data', {}).get('grpc', {}).get('result', {}).get('attempts', [])

            # skip rows with only one error attempt
            if len(attempts) == 1 and attempts[0].get('error') is not None:
                error_row_count += 1
                a = attempts[0]

                # check that there is NO real gRPC info
                has_grpc_data = (
                    a.get("services") or
                    a.get("service_descriptions") or
                    # a.get("http_status") or
                    a.get("grpc_status",None)!= None or
                    a.get("grpc_message") 
                )

                if not has_grpc_data:
                    pure_error_rows += 1
                    continue 

            # keep everything else
            fout.write(json.dumps(row) + "\n")
            kept_count += 1
    logging.info("Finished filtering: %s", input_file)
    logging.info(f"Total rows: {row_count}")
    logging.info(f"Rows with errors (skipped): {error_row_count}")
    logging.info(f"Pure error rows (no gRPC info): {pure_error_rows}")
    logging.info(f"Rows kept: {kept_count}")

    
def main():
    parser = argparse.ArgumentParser(
        description="Filter gRPC results to remove pure error rows."
    )

    parser.add_argument("--port", help="Base port for gRPC connections.")
    parser.add_argument("--base-path", help="Base input directory.")


    args = parser.parse_args()

    log_file = Path(args.base_path) / str(args.port) / "filter_errors.log"
    setup_logging(log_file)

    logging.info("=" * 80)
    logging.info("Starting gRPC result filtering")
    logging.info("Port: %s", args.port)
    logging.info("Input base dir: %s", args.base_path)
    logging.info("Log file: %s", log_file)
    logging.info("=" * 80)



    for mode in ["Plaintext", "TLS"]:
        logging.info("Processing port %s - %s", args.port, mode)

        input_file = (
            f"{args.base_path}/{args.port}/{mode}/{args.port}.jsonl"
        )

        output_file = (
            f"{args.base_path}/{args.port}/{mode}/{args.port}_filtered.jsonl"
        )

        filter_grpc_results(input_file, output_file)


    logging.info("=" * 80)
    logging.info("Filtering completed")

    logging.info("=" * 80)


if __name__ == "__main__":
    main()
