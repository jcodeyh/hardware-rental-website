#!/usr/bin/env bash
set -euo pipefail

RG=${RG:-Data_Management}
APP=${APP:-hardware-rental}
HERE=$(cd "$(dirname "$0")" && pwd)
VARS='${AZURE_SUBSCRIPTION_ID} ${IMAGE_TAG} ${SESSION_SECRET} ${HARDWARE_TEAM_CODE} ${GHCR_TOKEN}'

render() {
  : "${AZURE_SUBSCRIPTION_ID:?}" "${IMAGE_TAG:?}" "${SESSION_SECRET:?}" "${HARDWARE_TEAM_CODE:?}" "${GHCR_TOKEN:?}"
  envsubst "$VARS" < "$HERE/containerapp.yaml"
}

case "${1:-}" in
  render)
    render
    ;;
  apply)
    file=$(mktemp)
    trap 'rm -f "$file"' EXIT
    render > "$file"
    if az containerapp show -n "$APP" -g "$RG" -o none 2>/dev/null; then
      az containerapp update -n "$APP" -g "$RG" --yaml "$file" -o none
    else
      az containerapp create -n "$APP" -g "$RG" --yaml "$file" -o none
    fi
    az containerapp show -n "$APP" -g "$RG" --query properties.configuration.ingress.fqdn -o tsv
    ;;
  status)
    az containerapp revision list -n "$APP" -g "$RG" \
      --query "[?properties.active].{revision:name,state:properties.runningState,replicas:properties.replicas,created:properties.createdTime}" -o table
    ;;
  logs)
    az containerapp logs show -n "$APP" -g "$RG" --container "${2:-bff}" --tail "${3:-50}"
    ;;
  *)
    echo "usage: $0 render | apply | status | logs [gateway|client|bff|dataservice] [lines]" >&2
    exit 2
    ;;
esac
