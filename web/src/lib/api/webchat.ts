import { api } from "@/lib/api/client";

export type WebchatWidget = {
  id: string;
  name: string;
  enabled: boolean;
  key_prefix: string;
  allowed_origins: string[] | null;
  greeting: string | null;
  widget_key?: string;
  created_at: string | null;
  updated_at: string | null;
};

export function listWebchatWidgets() {
  return api.get<{ items: WebchatWidget[] }>("/v1/webchat/widgets");
}

export function createWebchatWidget(body: {
  name: string;
  greeting?: string;
  allowed_origins?: string[];
  enabled?: boolean;
}) {
  return api.post<WebchatWidget>("/v1/webchat/widgets", body);
}

export function updateWebchatWidget(
  id: string,
  body: Partial<{
    name: string;
    greeting: string | null;
    allowed_origins: string[] | null;
    enabled: boolean;
  }>,
) {
  return api.patch<WebchatWidget>(
    `/v1/webchat/widgets/${encodeURIComponent(id)}`,
    body,
  );
}

export function rotateWebchatWidgetKey(id: string) {
  return api.post<WebchatWidget>(
    `/v1/webchat/widgets/${encodeURIComponent(id)}/rotate-key`,
  );
}

export function deleteWebchatWidget(id: string) {
  return api.delete<{ ok: boolean }>(
    `/v1/webchat/widgets/${encodeURIComponent(id)}`,
  );
}

export function embedSnippet(apiBase: string, widgetKey: string): string {
  return `<!-- BizVoice Website Chat -->
<script>
(async function () {
  const API = ${JSON.stringify(apiBase)};
  const KEY = ${JSON.stringify(widgetKey)};
  const session = await fetch(API + "/v1/public/webchat/sessions", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "X-Widget-Key": KEY,
    },
    body: JSON.stringify({ visitor_name: "Website visitor" }),
  }).then((r) => r.json());
  // Poll: GET /v1/public/webchat/sessions/{id}/messages with X-Webchat-Session
  // Post: POST .../messages { body } with X-Webchat-Session
  console.log("BizVoice webchat session", session.session_id);
})();
</script>`;
}
