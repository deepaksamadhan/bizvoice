import { api } from "@/lib/api/client";

export type ToolItem = {
  id: string;
  name: string;
  display_name: string;
  description: string | null;
  handler_key: string;
  schema_json: Record<string, unknown>;
  risk_level: string;
  is_system: boolean;
  is_active: boolean;
  handler_registered: boolean;
  created_at: string | null;
  updated_at: string | null;
};

export type ToolInvocation = {
  id: string;
  tool_name: string;
  handler_key: string;
  status: string;
  error: string | null;
  duration_ms: number | null;
  arguments_summary: string | null;
  result_summary: string | null;
  created_at: string | null;
};

export function listTools(activeOnly = false) {
  const q = activeOnly ? "?active_only=true" : "";
  return api.get<{ items: ToolItem[]; code_catalog: string[] }>(
    `/v1/tools${q}`,
  );
}

export function updateTool(
  name: string,
  body: { is_active?: boolean; display_name?: string; description?: string },
) {
  return api.patch<ToolItem>(
    `/v1/tools/${encodeURIComponent(name)}`,
    body,
  );
}

export function listToolInvocations(limit = 40, toolName?: string) {
  const params = new URLSearchParams({ limit: String(limit) });
  if (toolName) params.set("tool_name", toolName);
  return api.get<{ items: ToolInvocation[] }>(
    `/v1/tools/invocations?${params.toString()}`,
  );
}
