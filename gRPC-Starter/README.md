# 🔑 Security Risks of Self-Generated Certificates


### 1. Improper Trust Model

A plain self-signed cert must be distributed to every client manually. If you rotate it, every client must update → high risk of mistakes (some clients may still trust old certs, some may be misconfigured to accept any cert).

If you set clients to “trust any certificate” (e.g., onBadCertificate: true in Flutter), you’ve effectively disabled TLS security. Attackers can MITM with any cert.

**Mitigation**: Use a CA (internal or public) as a trust anchor, not a bare self-signed leaf cert.

### 2. Long-Lived or Never-Rotated Certs

If you generate one cert and use it “forever,” compromise of the private key = permanent compromise. If you forget to rotate before expiry, services suddenly break.

**Mitigation**: Use short lifetimes (30–90 days) and automated renewal (ACME, cert-manager, Vault, Smallstep, etc.).

### 3. Key Management Errors

Leaving private keys inside images (COPY server.key in a Dockerfile) → anyone with image access can steal them. Committing certs/keys to GitHub (even private repos) → common real-world leak. Sharing one private key across multiple servers → if one is hacked, all are compromised.

**Mitigation**: Store keys only on the host or via secret managers (Kubernetes Secrets, Docker secrets, Vault, AWS KMS). Never bake keys into container images. One keypair per identity/service.

### 4. Improper Identity in Certificates

If you don’t set proper Subject Alternative Names (SANs), clients may skip hostname verification (often developers just disable it).

If SANs are too broad (e.g., wildcard DNS:*), you create unnecessary trust.

**Mitigation**: Always issue certs with exactly the SANs your clients will connect to (DNS:server, DNS:myservice.svc.cluster.local).

### 6. No Revocation Mechanism

With DIY certs, if a key leaks, there’s often no way to revoke it. Clients will happily keep trusting until expiry.

**Mitigation**: Maintain a revocation mechanism (CRL/OCSP) or use short-lived certs so compromises naturally expire quickly.

### 7. Operational Mistakes

Forgetting to secure the CA private key = disaster (attackers can mint unlimited valid certs).

Using the Root CA directly for signing end-entity certs = if compromised, your entire trust chain collapses.

**Mitigation**: Keep Root CA offline (only used to sign an intermediate). Use Intermediate CAs for day-to-day signing. Audit issuance/renewal processes.

