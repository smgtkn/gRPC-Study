#!/usr/bin/env bash
set -euo pipefail

PORT="443"

BASE_RESULTS="/home/stekin/Results/"
ZMAP_BASE="${BASE_RESULTS}/Zmap-Hits"
GRPC_BASE="${BASE_RESULTS}/gRPC-Results"

BLOCKLIST="/home/stekin/gRPC-Study/Scan/Scan-Inputs/blocklist_v4.txt"

ZMAP_DIR="${ZMAP_BASE}/${PORT}"
ZMAP_OUTPUT="${ZMAP_DIR}/all_hits_${PORT}.csv"
ZMAP_METADATA="${ZMAP_DIR}/all_hits_metadata.json"

GRPC_PORT_DIR="${GRPC_BASE}/${PORT}"
PLAINTEXT_DIR="${GRPC_PORT_DIR}/Plaintext"
TLS_DIR="${GRPC_PORT_DIR}/TLS"
ZGRAB_METADATA_PLAIN="${GRPC_PORT_DIR}/Plaintext/zgrab_metadata.json"
ZGRAB_METADATA_TLS="${GRPC_PORT_DIR}/TLS/zgrab_metadata.json"
PLAINTEXT_OUTPUT="${PLAINTEXT_DIR}/${PORT}.jsonl"
TLS_OUTPUT="${TLS_DIR}/${PORT}.jsonl"

USER_AGENT='UMD-gRPC-Research (academic gRPC measurement; https://www.cs.umd.edu/~stekin/scan/; contact: baddatalab@umd.edu)'

echo "============================================================"
echo "Preparing directories for port ${PORT}"
echo "============================================================"

mkdir -p "$ZMAP_DIR"
mkdir -p "$PLAINTEXT_DIR"
mkdir -p "$TLS_DIR"

echo "Created or verified:"
echo "  $ZMAP_DIR"
echo "  $PLAINTEXT_DIR"
echo "  $TLS_DIR"

echo "============================================================"
echo "Starting full gRPC pipeline for port ${PORT}"
echo "============================================================"

# echo "[1/7] Running zmap on port ${PORT}"

# sudo zmap -p "$PORT" -r 25000 \
#     -b "$BLOCKLIST" \
#     -o "$ZMAP_OUTPUT" \
#     -m "$ZMAP_METADATA"

# echo "[1/7] zmap complete"
# echo "Hits: $ZMAP_OUTPUT"

# echo "[2/7] Running zgrab2 plaintext gRPC scan"

# /root/gRPC-Study/zgrab2/zgrab2 grpc \
#     --target-timeout 60s \
#     --port "$PORT" \
#     --try-v1alpha \
#     --probe-describe \
#     --user-agent "$USER_AGENT" \
#     --input-file "$ZMAP_OUTPUT" \
#     --output-file "$PLAINTEXT_OUTPUT" \
#     --metadata-file "$ZGRAB_METADATA_PLAIN"

# echo "[2/7] plaintext zgrab2 complete"
# echo "Plaintext output: $PLAINTEXT_OUTPUT"

# echo "[3/7] Running zgrab2 TLS gRPC scan"

/home/stekin/gRPC-Study/zgrab2/zgrab2 grpc \
    --target-timeout 60s \
    --use-tls \
    --port "$PORT" \
    --try-v1alpha \
    --probe-describe \
    --user-agent "$USER_AGENT" \
    --input-file "$ZMAP_OUTPUT" \
    --output-file "$TLS_OUTPUT" \
    --metadata-file "$ZGRAB_METADATA_TLS"

echo "[3/7] TLS zgrab2 complete"
echo "TLS output: $TLS_OUTPUT"

echo "[4/7] Running 01 retry_grpc_describe"

python3 /home/stekin/gRPC-Study/Scan/Scan-Pipeline/retry_grpc_describe_01.py \
    --port "$PORT" \
    --base-path "$GRPC_BASE" \
    --timeout 50

echo "[4/7] 01 complete"

echo "[5/7] Running 02 filter_errors"

python3 /home/stekin/gRPC-Study/Scan/Scan-Pipeline/filter_errors_02.py \
    --port "$PORT" \
    --base-path "$GRPC_BASE"

echo "[5/7] 02 complete"

echo "[6/7] Running 03 merge_retries"

python3 /home/stekin/gRPC-Study/Scan/Scan-Pipeline/merge_retries_03.py \
    --port "$PORT" \
    --base-path "$GRPC_BASE" \
    --mode both

echo "[6/7] 03 complete"

echo "[7/7] Running 04 product-specific grpcurl requests"

python3 /home/stekin/gRPC-Study/Scan/Scan-Pipeline/run_product_specific_requests_04.py \
    --port "$PORT" \
    --base-path "$GRPC_BASE" \
    --target-product sonic \
    --target-service   gnoi.system.System \
    --method-name Time \
    --import-path "/home/stekin/gRPC-Study/Scan/Analysis/Products/api" \
    --import-path   "/home/stekin/gRPC-Study/Scan/Analysis/Products/api/googleapis" \
    --proto-file  github.com/openconfig/gnoi/system/system.proto
    # --no-filter-by-product-name





echo "============================================================"
echo "Full pipeline complete for port ${PORT}"
echo "============================================================"
echo "Zmap hits:            ${ZMAP_OUTPUT}"
echo "Plaintext zgrab:      ${PLAINTEXT_OUTPUT}"
echo "TLS zgrab:            ${TLS_OUTPUT}"
echo "Port result dir:      ${GRPC_PORT_DIR}"
echo "gRPC request output:  ${GRPC_PORT_DIR}/${PORT}_auth_test.jsonl"