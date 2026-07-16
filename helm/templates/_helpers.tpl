{{- define "contract-analyzer-agent.name" -}}
{{- default .Chart.Name .Values.nameOverride | trunc 63 | trimSuffix "-" }}
{{- end }}

{{- define "contract-analyzer-agent.fullname" -}}
{{- if .Values.fullnameOverride }}
{{- .Values.fullnameOverride | trunc 63 | trimSuffix "-" }}
{{- else }}
{{- contract-analyzer-agent := default .Chart.Name .Values.nameOverride }}
{{- if contains contract-analyzer-agent .Release.Name }}
{{- .Release.Name | trunc 63 | trimSuffix "-" }}
{{- else }}
{{- printf "%s-%s" .Release.Name contract-analyzer-agent | trunc 63 | trimSuffix "-" }}
{{- end }}
{{- end }}
{{- end }}

{{- define "contract-analyzer-agent.labels" -}}
helm.sh/chart: {{ include "contract-analyzer-agent.name" . }}-{{ .Chart.Version | replace "+" "_" }}
{{ include "contract-analyzer-agent.selectorLabels" . }}
{{- if .Chart.AppVersion }}
app.kubernetes.io/version: {{ .Chart.AppVersion | quote }}
{{- end }}
app.kubernetes.io/managed-by: {{ .Release.Service }}
{{- end }}

{{- define "contract-analyzer-agent.selectorLabels" -}}
app.kubernetes.io/name: {{ include "contract-analyzer-agent.name" . }}
app.kubernetes.io/instance: {{ .Release.Name }}
{{- end }}
{{- define "contract-analyzer-agent.serviceAccountName" -}}
{{- if .Values.serviceAccount.create }}
{{- default (include "contract-analyzer-agent.fullname" .) .Values.serviceAccount.name }}
{{- else }}
{{- default "default" .Values.serviceAccount.name }}
{{- end }}
{{- end }}
