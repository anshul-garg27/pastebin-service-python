#!/bin/bash
# kind-up.sh: Start Kind cluster for local Kubernetes development

set -e

CLUSTER_NAME="pastebin-cluster"

echo "🚀 Starting Kind cluster: $CLUSTER_NAME"

# Check if cluster already exists
if kind get clusters | grep -q "^$CLUSTER_NAME$"; then
    echo "✅ Cluster $CLUSTER_NAME already exists"
    exit 0
fi

# Create cluster with custom config
cat <<EOF | kind create cluster --name $CLUSTER_NAME --config -
kind: Cluster
apiVersion: kind.x-k8s.io/v1alpha4
nodes:
- role: control-plane
  kubeadmConfigPatches:
  - |
    kind: InitConfiguration
    nodeRegistration:
      kubeletExtraArgs:
        node-labels: "ingress-ready=true"
  extraPortMappings:
  - containerPort: 80
    hostPort: 80
    protocol: TCP
  - containerPort: 443
    hostPort: 443
    protocol: TCP
  - containerPort: 30080
    hostPort: 8085
    protocol: TCP
EOF

echo "⏳ Waiting for cluster to be ready..."
kubectl wait --for=condition=Ready nodes --all --timeout=90s

echo "📦 Installing NGINX Ingress Controller..."
kubectl apply -f https://raw.githubusercontent.com/kubernetes/ingress-nginx/main/deploy/static/provider/kind/deploy.yaml

echo "⏳ Waiting for ingress controller to be ready..."
kubectl wait --namespace ingress-nginx \
  --for=condition=ready pod \
  --selector=app.kubernetes.io/component=controller \
  --timeout=90s

echo "✅ Kind cluster $CLUSTER_NAME is ready!"
echo "💡 Use 'kubectl cluster-info' to verify connection"
echo "💡 Use 'kind delete cluster --name $CLUSTER_NAME' to clean up"
