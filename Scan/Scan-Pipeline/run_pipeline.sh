#!/usr/bin/env bash
set -euo pipefail

PORT="50051"
GRPC_STUDY="/root/gRPC-Study"
BASE_RESULTS="/mnt/volume_sfo2_01/Results_new"

CODE_BASE="${GRPC_STUDY}/Scan/Scan-Pipeline"
BLOCKLIST="${GRPC_STUDY}/Scan/Scan-Inputs/blocklist_v4.txt"
RPC_SPEC_DICT="${GRPC_STUDY}/Scan/Scan-Pipeline/products.jsonl"
GRPC_FINGERPRINT_DICT="${GRPC_STUDY}/Scan/Matching/grpc_dictionary_aggregated.json"

ZMAP_BASE="${BASE_RESULTS}/Zmap-Hits"
GRPC_BASE="${BASE_RESULTS}/gRPC-Results"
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

#echo "[1/8] Running zmap on port ${PORT}"

# sudo zmap -p "$PORT" -r 25000 \
#     -b "$BLOCKLIST" \
#     -o "$ZMAP_OUTPUT" \
#     -m "$ZMAP_METADATA"

# echo "[1/8] zmap complete"
# echo "Hits: $ZMAP_OUTPUT"

# echo "[2/8] Running zgrab2 plaintext gRPC scan"

# $GRPC_STUDY/zgrab2/zgrab2 grpc \
#     --target-timeout 60s \
#     --port "$PORT" \
#     --try-v1alpha \
#     --probe-describe \
#     --user-agent "$USER_AGENT" \
#     --input-file "$ZMAP_OUTPUT" \
#     --output-file "$PLAINTEXT_OUTPUT" \
#     --metadata-file "$ZGRAB_METADATA_PLAIN"

# echo "[2/8] plaintext zgrab2 complete"
# echo "Plaintext output: $PLAINTEXT_OUTPUT"

# echo "[3/8] Running zgrab2 TLS gRPC scan"

# $GRPC_STUDY/zgrab2/zgrab2 grpc \
#     --target-timeout 60s \
#     --use-tls \
#     --port "$PORT" \
#     --try-v1alpha \
#     --probe-describe \
#     --user-agent "$USER_AGENT" \
#     --input-file "$ZMAP_OUTPUT" \
#     --output-file "$TLS_OUTPUT" \
#     --metadata-file "$ZGRAB_METADATA_TLS"

# echo "[3/8] TLS zgrab2 complete"
# echo "TLS output: $TLS_OUTPUT"

# echo "[4/8] Running retry_grpc_describe"

# python3 $CODE_BASE/retry_grpc_describe_01.py \
#     --port "$PORT" \
#     --base-path "$GRPC_BASE" \
#     --timeout 50

# echo "[4/8] retry_grpc_describe complete"

# echo "[5/8] Running filter_errors"

# python3 $CODE_BASE/filter_errors_02.py \
#     --port "$PORT" \
#     --base-path "$GRPC_BASE"

# echo "[5/8] filter_errors complete"

# echo "[6/8] Running merge_retries"

# python3 $CODE_BASE/merge_retries_03.py \
#     --port "$PORT" \
#     --base-path "$GRPC_BASE" \
#     --mode both

# echo "[6/8] merge_retries complete"

echo "[7/8] Fingerprinting gRPC services"

python3 $CODE_BASE/fingerprint_04.py \
    --port "$PORT" \
    --base-path "$GRPC_BASE" \
    --grpc-dict "$GRPC_FINGERPRINT_DICT" 


echo "[7/8] Fingerprinting gRPC services complete"

echo "[8/8] Sending product-specific gRPC requests"

python3 $CODE_BASE/send_product_specific_requests_05.py \
    --port "$PORT" \
    --base-path "$GRPC_BASE" \
    --rpc-dict-path "$RPC_SPEC_DICT"


echo "[8/8] Sending product-specific gRPC requests complete"


echo "============================================================"
echo "Full pipeline complete for port ${PORT}"
echo "============================================================"
echo "Zmap hits:            ${ZMAP_OUTPUT}"
echo "Plaintext zgrab:      ${PLAINTEXT_OUTPUT}"
echo "TLS zgrab:            ${TLS_OUTPUT}"
echo "Port result dir:      ${GRPC_PORT_DIR}"
echo "gRPC request output:  ${GRPC_PORT_DIR}/${PORT}_auth_test.jsonl"