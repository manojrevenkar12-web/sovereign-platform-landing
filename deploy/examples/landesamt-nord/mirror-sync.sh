#!/usr/bin/env bash
# Copy the release's images into the customer's mirror. Run from a host that can reach both.
set -euo pipefail
skopeo copy --all docker://ghcr.io/manojrevenkar12-web/sovereign-platform-landing/rag-service:0.3.0 docker://registry.landesamt-nord.example/hep/rag-service:0.3.0
skopeo copy --all docker://ghcr.io/manojrevenkar12-web/hep/vector-store:2.4.1 docker://registry.landesamt-nord.example/hep/hep/vector-store:2.4.1
skopeo copy --all docker://ghcr.io/manojrevenkar12-web/hep/reranker:1.9.0 docker://registry.landesamt-nord.example/hep/hep/reranker:1.9.0
