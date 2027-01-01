# Tools image for scripts/ignite.sh (#2415): run ignite with `make ignite-docker`, with nothing but
# Docker on the host. Every tool is at an exact version (ADR-040) and the build fails if one prints
# another. No credentials or cloud config go in: nothing is copied from the host, and sign-ins come
# from ~/.azure and ~/.kube, mounted at run time. Covers --provider azure (no aws or gcloud CLI).
#
# Base: Microsoft's Azure CLI image (Azure Linux 3.0), multi-arch, by digest. It carries az, jq,
# openssl, curl and bash; their versions are checked below so a new digest cannot change them unseen.
FROM mcr.microsoft.com/azure-cli:2.94.1@sha256:32a819682322c5479caff119b47bf5d74ee2c745f779220b719046560c37903a

ARG TARGETARCH
# In the base image.
ARG AZURE_CLI_VERSION=2.94.1-1.azl3
ARG JQ_VERSION=1.7.1-8.azl3
ARG OPENSSL_VERSION=3.3.7-9.azl3
# From Azure Linux's repositories; tdnf checks their signatures. kubelogin for Azure RBAC clusters,
# gawk and htpasswd (httpd-tools) for a real run's leftover check and Dex test users.
ARG GAWK_VERSION=5.2.2-2.azl3
ARG HTTPD_TOOLS_VERSION=2.4.72-1.azl3
ARG KUBELOGIN_VERSION=0.2.23-1.azl3
# The pins in tools.versions; checksums from the publishers (terraform SHA256SUMS, kubectl .sha256).
ARG TERRAFORM_VERSION=1.17.3
ARG KUBECTL_VERSION=1.37.4

RUN set -eux; \
    tdnf install -y "gawk-${GAWK_VERSION}" "httpd-tools-${HTTPD_TOOLS_VERSION}" "kubelogin-${KUBELOGIN_VERSION}"; \
    tdnf clean all

RUN set -eux; \
    case "${TARGETARCH}" in \
      amd64) terraform_sha=c020da3e2b9e6ab1484119034bfe4233aa2b1669fc10e2455edded020ccd0510 kubectl_sha=dbb78632a3ce9f64c5dbe98bf4200d3063ef67f806745cdf95caf0e1497f4ca8 ;; \
      arm64) terraform_sha=f776c79bfd8ab9c2ddef36a2a2c27b8b44f9cd0ab56f7e6ce1e39e5884a985db kubectl_sha=266da77a984d697e61062c7e37ddfee81b95804913ea7e564a9188a04784d871 ;; \
      *) echo "unsupported TARGETARCH '${TARGETARCH}': build with BuildKit for amd64 or arm64" >&2; exit 1 ;; \
    esac; \
    mkdir /tmp/dl; \
    cd /tmp/dl; \
    curl -fsSLo terraform.zip "https://releases.hashicorp.com/terraform/${TERRAFORM_VERSION}/terraform_${TERRAFORM_VERSION}_linux_${TARGETARCH}.zip"; \
    echo "${terraform_sha}  terraform.zip" | sha256sum -c -; \
    python3 -m zipfile -e terraform.zip .; \
    install -m 0755 terraform /usr/local/bin/terraform; \
    curl -fsSLo kubectl "https://dl.k8s.io/release/v${KUBECTL_VERSION}/bin/linux/${TARGETARCH}/kubectl"; \
    echo "${kubectl_sha}  kubectl" | sha256sum -c -; \
    install -m 0755 kubectl /usr/local/bin/kubectl; \
    cd /; \
    rm -r /tmp/dl

# terraform never phones home; HOME is writable by the --user the make target runs as.
ENV CHECKPOINT_DISABLE=1 HOME=/home/ignite

# The tool check: what ignite.sh needs on Azure, each at its pin.
RUN set -eux; \
    install -d -m 1777 /home/ignite; \
    rpm -q "azure-cli-${AZURE_CLI_VERSION}" "jq-${JQ_VERSION}" "openssl-${OPENSSL_VERSION}" \
      "gawk-${GAWK_VERSION}" "httpd-tools-${HTTPD_TOOLS_VERSION}" "kubelogin-${KUBELOGIN_VERSION}"; \
    terraform version | head -n 1 | grep -qx "Terraform v${TERRAFORM_VERSION}"; \
    kubectl version --client | grep -qx "Client Version: v${KUBECTL_VERSION}"; \
    for tool in kubectl terraform jq base64 openssl az kubelogin awk htpasswd curl; do command -v "$tool"; done

# Not root by default (Trivy DS-0002); make ignite-docker still runs as your own --user.
USER 10001:10001
WORKDIR /workspace
CMD ["bash"]
