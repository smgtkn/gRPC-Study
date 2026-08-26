# gRPC Study

This repository contains the measurement, fingerprinting, and analysis components used in our study of Internet-exposed gRPC services.

## Repository Structure

### Measurement Pipeline

The measurement pipeline and supporting scripts are located in [`Scan/Scan-Pipeline/`](Scan/Scan-Pipeline/).

The complete sequence of pipeline stages is documented in:

- [`Scan/Scan-Pipeline/run_pipeline.sh`](Scan/Scan-Pipeline/run_pipeline.sh)

### Repository Candidate Generation

- Extract signatures from seed-scan reflection results:  
  [`Scan/Matching/extract_signatures.ipynb`](Scan/Matching/extract_signatures.ipynb)

- Generate candidate repositories using GPT-5 (including the complete prompt):  
  [`Scan/Matching/llm_identify_grpc_products.ipynb`](Scan/Matching/llm_identify_grpc_products.ipynb)

- List of manually verified repositories and their URLs:  
  [`Scan/Matching/product_repos.json`](Scan/Matching/product_repos.json)

### Fingerprint Dataset

The fingerprint dataset is available at:

- [`Scan/Matching/grpc_dictionary_aggregated.json`](Scan/Matching/grpc_dictionary_aggregated.json)

### Fingerprint Generation and Matching

- Generate fingerprints from Protocol Buffer definitions in App repositories:  
  [`Scan/Matching/parse_proto_for_fingerprint.ipynb`](Scan/Matching/parse_proto_for_fingerprint.ipynb)

- Match seed-scan reflection results against the fingerprint dataset:  
  [`Scan/Matching/match_products_to_grpc_dict.ipynb`](Scan/Matching/match_products_to_grpc_dict.ipynb)

- Fingerprint endpoints collected during the final scan:  
  [`Scan/Scan-Pipeline/fingerprint_04.py`](Scan/Scan-Pipeline/fingerprint_04.py)

> **Note:** `match_products_to_grpc_dict.ipynb` analyzes the seed scan. The final scan uses `fingerprint_04.py`.

### Analysis

- General status-code and plaintext-versus-TLS statistics:  
  [`Scan/Analysis/generic_stats.ipynb`](Scan/Analysis/generic_stats.ipynb)

- TLS certificate analysis:  
  [`Scan/Analysis/tls_analysis.ipynb`](Scan/Analysis/tls_analysis.ipynb)

- Fingerprinting and authentication-test analysis:  
  [`Scan/Analysis/auth_stats.ipynb`](Scan/Analysis/auth_stats.ipynb)

- Authentication analysis for application-specific ports 7233 and 9339:  
  [`Scan/Analysis/auth_stats_specific_ports.ipynb`](Scan/Analysis/auth_stats_specific_ports.ipynb)

- Keyword based RPC analysis:

  [`Scan/Analysis/grpc_family_and_method_analysis.py`](Scan/Analysis/grpc_family_and_method_analysis.py)
