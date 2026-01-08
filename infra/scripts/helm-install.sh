#!/bin/bash
# helm-install.sh: Install Helm chart for Pastebin service

set -e

NAMESPACE="pastebin"
RELEASE_NAME="pastebin"

echo "🎯 Installing Pastebin service via Helm"

# Create namespace
kubectl create namespace $NAMESPACE --dry-run=client -o yaml | kubectl apply -f -

# Add Prometheus community repo for monitoring
echo "📊 Adding Prometheus Helm repo..."
helm repo add prometheus-community https://prometheus-community.github.io/helm-charts
helm repo add grafana https://grafana.github.io/helm-charts
helm repo update

# Install Prometheus stack
echo "🔍 Installing Prometheus monitoring stack..."
helm upgrade --install prometheus prometheus-community/kube-prometheus-stack \
  --namespace $NAMESPACE \
  --set grafana.adminPassword=admin \
  --set prometheus.prometheusSpec.serviceMonitorSelectorNilUsesHelmValues=false \
  --wait --timeout=300s

# Install Redis (optional, if WITH_REDIS=true)
if [[ "${WITH_REDIS:-true}" == "true" ]]; then
    echo "🗄️ Installing Redis..."
    helm upgrade --install redis oci://registry-1.docker.io/bitnamicharts/redis \
      --namespace $NAMESPACE \
      --set auth.enabled=false \
      --set replica.replicaCount=1 \
      --wait --timeout=120s
fi

# Create Pastebin deployment
echo "📝 Creating Pastebin deployment..."
cat <<EOF | kubectl apply -f -
apiVersion: apps/v1
kind: Deployment
metadata:
  name: pastebin-api
  namespace: $NAMESPACE
  labels:
    app: pastebin-api
spec:
  replicas: 2
  selector:
    matchLabels:
      app: pastebin-api
  template:
    metadata:
      labels:
        app: pastebin-api
    spec:
      containers:
      - name: api
        image: pastebin-api:latest
        imagePullPolicy: Never
        ports:
        - containerPort: 8085
        env:
        - name: WITH_REDIS
          value: "${WITH_REDIS:-true}"
        - name: REDIS_URL
          value: "redis://redis-master:6379"
        - name: API_HOST
          value: "0.0.0.0"
        - name: API_PORT
          value: "8085"
        resources:
          requests:
            memory: "128Mi"
            cpu: "100m"
          limits:
            memory: "512Mi"
            cpu: "500m"
        readinessProbe:
          httpGet:
            path: /readyz
            port: 8085
          initialDelaySeconds: 10
          periodSeconds: 5
        livenessProbe:
          httpGet:
            path: /healthz
            port: 8085
          initialDelaySeconds: 30
          periodSeconds: 10
---
apiVersion: v1
kind: Service
metadata:
  name: pastebin-api
  namespace: $NAMESPACE
  labels:
    app: pastebin-api
spec:
  selector:
    app: pastebin-api
  ports:
  - port: 8085
    targetPort: 8085
    nodePort: 30080
  type: NodePort
---
apiVersion: monitoring.coreos.com/v1
kind: ServiceMonitor
metadata:
  name: pastebin-api
  namespace: $NAMESPACE
  labels:
    app: pastebin-api
spec:
  selector:
    matchLabels:
      app: pastebin-api
  endpoints:
  - port: "8085"
    path: /metrics
    interval: 15s
---
apiVersion: autoscaling/v2
kind: HorizontalPodAutoscaler
metadata:
  name: pastebin-api
  namespace: $NAMESPACE
spec:
  scaleTargetRef:
    apiVersion: apps/v1
    kind: Deployment
    name: pastebin-api
  minReplicas: 1
  maxReplicas: 3
  metrics:
  - type: Resource
    resource:
      name: cpu
      target:
        type: Utilization
        averageUtilization: 70
EOF

echo "⏳ Waiting for deployment to be ready..."
kubectl wait --for=condition=available deployment/pastebin-api -n $NAMESPACE --timeout=120s

echo "✅ Pastebin service installed successfully!"
echo ""
echo "🔗 Access URLs:"
echo "   API: http://localhost:8085"
echo "   Prometheus: kubectl port-forward -n $NAMESPACE svc/prometheus-kube-prometheus-prometheus 9090:9090"
echo "   Grafana: kubectl port-forward -n $NAMESPACE svc/prometheus-grafana 3000:80 (admin/admin)"
echo ""
echo "📊 To check status:"
echo "   kubectl get pods -n $NAMESPACE"
echo "   kubectl logs -n $NAMESPACE deployment/pastebin-api"
