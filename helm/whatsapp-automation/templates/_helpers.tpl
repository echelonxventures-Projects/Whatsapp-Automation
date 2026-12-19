{{/*
Expand the name of the chart.
*/}}
{{- define "whatsapp-automation.name" -}}
{{- default .Chart.Name .Values.nameOverride | trunc 63 | trimSuffix "-" }}
{{- end }}

{{/*
Create a default fully qualified app name.
*/}}
{{- define "whatsapp-automation.fullname" -}}
{{- if .Values.fullnameOverride }}
{{- .Values.fullnameOverride | trunc 63 | trimSuffix "-" }}
{{- else }}
{{- $name := default .Chart.Name .Values.nameOverride }}
{{- if contains $name .Release.Name }}
{{- .Release.Name | trunc 63 | trimSuffix "-" }}
{{- else }}
{{- printf "%s-%s" .Release.Name $name | trunc 63 | trimSuffix "-" }}
{{- end }}
{{- end }}
{{- end }}

{{/*
Create chart name and version as used by the chart label.
*/}}
{{- define "whatsapp-automation.chart" -}}
{{- printf "%s-%s" .Chart.Name .Chart.Version | replace "+" "_" | trunc 63 | trimSuffix "-" }}
{{- end }}

{{/*
Common labels
*/}}
{{- define "whatsapp-automation.labels" -}}
helm.sh/chart: {{ include "whatsapp-automation.chart" . }}
{{ include "whatsapp-automation.selectorLabels" . }}
{{- if .Chart.AppVersion }}
app.kubernetes.io/version: {{ .Chart.AppVersion | quote }}
{{- end }}
app.kubernetes.io/managed-by: {{ .Release.Service }}
{{- end }}

{{/*
Selector labels
*/}}
{{- define "whatsapp-automation.selectorLabels" -}}
app.kubernetes.io/name: {{ include "whatsapp-automation.name" . }}
app.kubernetes.io/instance: {{ .Release.Name }}
{{- end }}

{{/*
Component labels
*/}}
{{- define "whatsapp-automation.componentLabels" -}}
{{- include "whatsapp-automation.labels" . }}
app.kubernetes.io/component: {{ . }}
{{- end }}

{{/*
Component selector labels
*/}}
{{- define "whatsapp-automation.componentSelectorLabels" -}}
{{- include "whatsapp-automation.selectorLabels" . }}
app.kubernetes.io/component: {{ . }}
{{- end }}

{{/*
Create the name of the service account to use
*/}}
{{- define "whatsapp-automation.serviceAccountName" -}}
{{- if .Values.serviceAccount.create }}
{{- default (include "whatsapp-automation.fullname" .) .Values.serviceAccount.name }}
{{- else }}
{{- default "default" .Values.serviceAccount.name }}
{{- end }}
{{- end }}

{{/*
Merge global and component resources
*/}}
{{- define "whatsapp-automation.mergeResources" -}}
{{- $global := .Values.global.resources }}
{{- $component := .Values }}
{{- if $component.resources }}
{{- merge $global $component.resources }}
{{- else }}
{{- $global }}
{{- end }}
{{- end }}

{{/*
Merge global and component security context
*/}}
{{- define "whatsapp-automation.mergeSecurityContext" -}}
{{- $global := .Values.global.securityContext }}
{{- $component := .Values }}
{{- if $component.securityContext }}
{{- merge $global $component.securityContext }}
{{- else }}
{{- $global }}
{{- end }}
{{- end }}

{{/*
Get image pull secrets
*/}}
{{- define "whatsapp-automation.imagePullSecrets" -}}
{{- $global := .Values.global.imagePullSecrets }}
{{- $component := .Values }}
{{- if $component.image.pullSecrets }}
{{- concat $global $component.image.pullSecrets }}
{{- else }}
{{- $global }}
{{- end }}
{{- end }}

{{/*
Get image reference
*/}}
{{- define "whatsapp-automation.image" -}}
{{- $registry := .Values.global.imageRegistry | default .Values.image.registry }}
{{- $repo := .Values.image.repository }}
{{- $tag := .Values.image.tag | default .Chart.AppVersion }}
{{- if $registry }}
{{- printf "%s/%s:%s" $registry $repo $tag }}
{{- else }}
{{- printf "%s:%s" $repo $tag }}
{{- end }}
{{- end }}

{{/*
Get component image reference
*/}}
{{- define "whatsapp-automation.componentImage" -}}
{{- $registry := .Values.global.imageRegistry | default .Values.image.registry }}
{{- $repo := .Values.image.repository }}
{{- $tag := .Values.image.tag | default .Chart.AppVersion }}
{{- if $registry }}
{{- printf "%s/%s:%s" $registry $repo $tag }}
{{- else }}
{{- printf "%s:%s" $repo $tag }}
{{- end }}
{{- end }}

{{/*
Merge global and component env
*/}}
{{- define "whatsapp-automation.mergeEnv" -}}
{{- $global := .Values.global.env | default list }}
{{- $component := .Values.env | default list }}
{{- concat $global $component }}
{{- end }}

{{/*
Merge global and component envFrom
*/}}
{{- define "whatsapp-automation.mergeEnvFrom" -}}
{{- $global := .Values.global.envFrom | default list }}
{{- $component := .Values.envFrom | default list }}
{{- concat $global $component }}
{{- end }}

{{/*
Get health check configuration
*/}}
{{- define "whatsapp-automation.healthChecks" -}}
{{- $global := .Values.global.healthChecks | default dict }}
{{- $component := .Values.healthChecks | default dict }}
{{- merge $global $component }}
{{- end }}

{{/*
Get external PostgreSQL config
*/}}
{{- define "whatsapp-automation.postgresqlExternal" -}}
{{- if not .Values.postgresql.enabled }}
{{- .Values.postgresql.external }}
{{- else }}
{{- dict }}
{{- end }}
{{- end }}

{{/*
Get external Redis config
*/}}
{{- define "whatsapp-automation.redisExternal" -}}
{{- if not .Values.redis.enabled }}
{{- .Values.redis.external }}
{{- else }}
{{- dict }}
{{- end }}
{{- end }}

{{/*
Get external MinIO config
*/}}
{{- define "whatsapp-automation.minioExternal" -}}
{{- if not .Values.minio.enabled }}
{{- .Values.minio.external }}
{{- else }}
{{- dict }}
{{- end }}
{{- end }}

{{/*
Get external MeiliSearch config
*/}}
{{- define "whatsapp-automation.meilisearchExternal" -}}
{{- if not .Values.meilisearch.enabled }}
{{- .Values.meilisearch.external }}
{{- else }}
{{- dict }}
{{- end }}
{{- end }}

{{/*
TLS configuration for ingress
*/}}
{{- define "whatsapp-automation.ingressTLS" -}}
{{- if .Values.ingress.tls }}
{{- toYaml .Values.ingress.tls | nindent 4 }}
{{- end }}
{{- end }}

{{/*
Generate secret keys
*/}}
{{- define "whatsapp-automation.secretKeys" -}}
{{- $secret := .Values.secret | default dict }}
{{- $keys := list
  "database-url"
  "redis-url"
  "minio-access-key"
  "minio-secret-key"
  "meilisearch-master-key"
  "whatsapp-api-token"
  "jwt-secret"
  "encryption-key"
}}
{{- range $keys }}
{{- if not (hasKey $secret .) }}
{{- printf "%s: %s" . (randAlphaNum 32 | b64enc) }}
{{- end }}
{{- end }}
{{- end }}

{{/*
Check if external secrets enabled
*/}}
{{- define "whatsapp-automation.externalSecretsEnabled" -}}
{{- and .Values.externalSecrets.enabled (not .Values.postgresql.enabled) }}
{{- end }}
