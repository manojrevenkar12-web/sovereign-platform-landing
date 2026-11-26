{{- define "rag.name" -}}{{ .Release.Name }}-rag{{- end -}}
{{- define "rag.labels" -}}
app.kubernetes.io/name: rag-service
app.kubernetes.io/instance: {{ .Release.Name }}
app.kubernetes.io/version: {{ .Chart.AppVersion | quote }}
app.kubernetes.io/part-of: hep
{{- end -}}
{{- define "rag.selector" -}}
app.kubernetes.io/name: rag-service
app.kubernetes.io/instance: {{ .Release.Name }}
{{- end -}}
{{- define "rag.image" -}}{{ .Values.image.registry }}/{{ .Values.image.repository }}:{{ .Values.image.tag }}{{- end -}}
{{- define "rag.podSecurityContext" -}}
runAsNonRoot: true
runAsUser: 10001
runAsGroup: 10001
fsGroup: 10001
seccompProfile:
  type: RuntimeDefault
{{- end -}}
{{- define "rag.containerSecurityContext" -}}
allowPrivilegeEscalation: false
readOnlyRootFilesystem: true
capabilities:
  drop: ["ALL"]
{{- end -}}
