#!/usr/bin/env bash
# Diagnostic : vérifie tout ce dont le projet a besoin côté Azure et affiche
# un résumé OK / PROBLÈME. Ne modifie rien.
# Usage (après `az login`) :  bash scripts/diagnose.sh
set -uo pipefail

# Toujours travailler depuis la racine du projet, d'où que le script soit lancé
cd "$(dirname "$0")/.." || exit 1

ok()   { echo "  [OK]       $*"; }
bad()  { echo "  [PROBLÈME] $*"; }
info() { echo "  [INFO]     $*"; }

echo "== 1. Compte et abonnement"
if ! az account show >/dev/null 2>&1; then
  bad "Pas connecté : lance 'az login' puis relance ce script."; exit 1
fi
SUB_NAME=$(az account show --query name -o tsv)
SUB_STATE=$(az account show --query state -o tsv)
info "Abonnement : ${SUB_NAME}"
if [ "$SUB_STATE" = "Enabled" ]; then ok "Abonnement actif"; else bad "Abonnement '${SUB_STATE}' (crédit épuisé ou expiré ?) : plus rien ne peut être créé"; fi
ROLE=$(az role assignment list --assignee "$(az ad signed-in-user show --query id -o tsv 2>/dev/null)" \
  --scope "/subscriptions/$(az account show --query id -o tsv)" --query "[].roleDefinitionName" -o tsv 2>/dev/null | tr '\n' ' ')
info "Tes rôles sur l'abonnement : ${ROLE:-inconnu}"

echo "== 2. Régions autorisées"
ALLOWED=$(az policy assignment list --disable-scope-strict-match \
  --query "[].parameters.listOfAllowedLocations.value" -o tsv 2>/dev/null | tr '\t' '\n' | sort -u | tr '\n' ' ')
if [ -z "$ALLOWED" ]; then
  ok "Aucune restriction de région trouvée"
else
  info "Régions autorisées : ${ALLOWED}"
  # Container Apps n'existe pas dans toutes les régions
  CA_REGIONS=$(az provider show -n Microsoft.App \
    --query "resourceTypes[?resourceType=='managedEnvironments'].locations[]" -o tsv 2>/dev/null \
    | tr '[:upper:]' '[:lower:]' | tr -d ' ' | sort -u | tr '\n' ' ')
  for r in $ALLOWED; do
    if echo " $CA_REGIONS " | grep -q " ${r} "; then ok "Container Apps disponible en ${r}"; else info "Container Apps NON disponible en ${r}"; fi
  done
fi
for f in infra/envs/dev.tfvars infra/envs/prod.tfvars; do
  if [ ! -f "$f" ]; then bad "$f introuvable"; continue; fi
  LOC=$(grep -E '^\s*location' "$f" | sed -E 's/.*"(.*)".*/\1/')
  if [ -n "$ALLOWED" ] && ! echo " $ALLOWED " | grep -q " ${LOC} "; then
    bad "$f : location = '${LOC}' n'est PAS autorisée sur ton abonnement"
  else
    ok "$f : location = '${LOC}'"
  fi
done

echo "== 3. Fournisseurs de ressources (bootstrap)"
for ns in Microsoft.App Microsoft.OperationalInsights Microsoft.KeyVault Microsoft.Storage Microsoft.ContainerRegistry; do
  S=$(az provider show -n "$ns" --query registrationState -o tsv 2>/dev/null)
  if [ "$S" = "Registered" ]; then ok "$ns"; else bad "$ns : ${S:-inconnu} (relance scripts/bootstrap.sh)"; fi
done

echo "== 4. Ressources du bootstrap"
if az group show -n rg-flights-bootstrap >/dev/null 2>&1; then ok "Groupe rg-flights-bootstrap"; else bad "Groupe rg-flights-bootstrap absent : lance scripts/bootstrap.sh"; fi
SA=$(az storage account list -g rg-flights-bootstrap --query "[?starts_with(name,'tfstate')].name | [0]" -o tsv 2>/dev/null)
ACR=$(az acr list -g rg-flights-bootstrap --query "[0].name" -o tsv 2>/dev/null)
if [ -n "$SA" ]; then ok "Stockage tfstate : ${SA}"; else bad "Pas de compte de stockage tfstate"; fi
if [ -n "$ACR" ]; then ok "Registre : ${ACR}"; else bad "Pas de registre ACR"; fi
BOOT_LOC=$(az group show -n rg-flights-bootstrap --query location -o tsv 2>/dev/null)
[ -n "$BOOT_LOC" ] && info "Région du bootstrap : ${BOOT_LOC}"
for f in .azure-pipelines.yml .azure-pipelines-destroy.yml; do
  if [ ! -f "$f" ]; then bad "$f introuvable"; continue; fi
  # on ignore les commentaires (l'en-tête du YAML mentionne CHANGE_ME)
  if grep -v '^\s*#' "$f" | grep -q "CHANGE_ME"; then bad "$f contient encore CHANGE_ME"; fi
  [ -n "$SA" ] && ! grep -q "$SA" "$f" 2>/dev/null && bad "$f : tfstateStorageAccount différent de ${SA}"
  [ -n "$ACR" ] && ! grep -q "$ACR" "$f" 2>/dev/null && bad "$f : acrName différent de ${ACR}"
done

echo "== 5. Image Docker (stage BUILD)"
if [ -n "$ACR" ]; then
  TAGS=$(az acr repository show-tags -n "$ACR" --repository flights --orderby time_desc --top 3 -o tsv 2>/dev/null | tr '\n' ' ')
  if [ -n "$TAGS" ]; then ok "Image flights présente, derniers tags : ${TAGS}"; else bad "Aucune image 'flights' : le stage BUILD n'a jamais réussi"; fi
fi

echo "== 6. Environnements déployés (stages CD)"
for ENV in dev prod; do
  RG="rg-flights-${ENV}"
  if ! az group show -n "$RG" >/dev/null 2>&1; then info "${ENV} : pas encore déployé"; continue; fi
  ok "${ENV} : groupe ${RG} présent"
  URL=$(az containerapp show -g "$RG" -n "ca-flights-${ENV}-dashboard" --query properties.configuration.ingress.fqdn -o tsv 2>/dev/null)
  RUN=$(az containerapp show -g "$RG" -n "ca-flights-${ENV}-dashboard" --query properties.runningStatus -o tsv 2>/dev/null)
  if [ -n "$URL" ]; then ok "${ENV} : dashboard https://${URL} (état : ${RUN:-?})"; else bad "${ENV} : dashboard absent"; fi
  LAST=$(az containerapp job execution list -g "$RG" -n "caj-flights-${ENV}-pipeline" \
    --query "sort_by([], &properties.startTime)[-3:].[properties.startTime, properties.status]" -o tsv 2>/dev/null)
  # shellcheck disable=SC2001
  if [ -n "$LAST" ]; then info "${ENV} : dernières exécutions du job :"; echo "$LAST" | sed 's/^/             /'; else info "${ENV} : le job n'a encore jamais tourné"; fi
  SAD=$(az storage account list -g "$RG" --query "[0].name" -o tsv 2>/dev/null)
  if [ -n "$SAD" ]; then
    N=$(az storage blob list --account-name "$SAD" --auth-mode key -c source --prefix flights/ --query "length(@)" -o tsv 2>/dev/null)
    if [ "${N:-0}" -gt 0 ]; then ok "${ENV} : ${N} fichiers mensuels dans 'source'"; else info "${ENV} : aucune donnée dans 'source' (scripts/upload_source.sh ${ENV})"; fi
  fi
done

echo
echo "Fini. Copie toute cette sortie et envoie-la si quelque chose est en PROBLÈME."