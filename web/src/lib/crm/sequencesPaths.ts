/** HubSpot-style Sequences index paths: /views/{view}/{list|board} */

export const SEQUENCE_VIEWS = ["all", "active", "draft"] as const;
export type SequenceViewId = (typeof SEQUENCE_VIEWS)[number];

export const SEQUENCE_VIEW_LABELS: Record<SequenceViewId, string> = {
  all: "All sequences",
  active: "Active",
  draft: "Draft",
};

export const SEQUENCE_LAYOUTS = ["list", "board"] as const;
export type SequenceLayoutId = (typeof SEQUENCE_LAYOUTS)[number];

export function isSequenceView(value: string): value is SequenceViewId {
  return (SEQUENCE_VIEWS as readonly string[]).includes(value);
}

export function isSequenceLayout(value: string): value is SequenceLayoutId {
  return (SEQUENCE_LAYOUTS as readonly string[]).includes(value);
}

export const SEQUENCES_ROOT = "/app/sales/sequences";

export function sequencesViewPath(
  view: SequenceViewId = "all",
  layout: SequenceLayoutId = "list",
): string {
  return `${SEQUENCES_ROOT}/views/${view}/${layout}`;
}

export function sequenceEditorPath(id: string): string {
  return `${SEQUENCES_ROOT}/${id}`;
}

export function layoutToSequenceViewType(
  layout: SequenceLayoutId,
): "table" | "board" {
  return layout === "board" ? "board" : "table";
}

export function sequenceViewTypeToLayout(
  viewType: "table" | "board",
): SequenceLayoutId {
  return viewType === "board" ? "board" : "list";
}

export const SEQUENCE_TABLE_COLUMNS = [
  { id: "name", label: "Sequence name", defaultOn: true },
  { id: "steps", label: "Steps", defaultOn: true },
  { id: "status", label: "Status", defaultOn: true },
  { id: "enrollments", label: "Active enrollments", defaultOn: true },
  { id: "updated", label: "Last updated", defaultOn: true },
  { id: "unenroll", label: "Unenroll flags", defaultOn: true },
] as const;

export type SequenceColumnId = (typeof SEQUENCE_TABLE_COLUMNS)[number]["id"];

export const SEQUENCE_BOARD_COLUMNS = [
  { id: "active", label: "Active", tone: "green" as const },
  { id: "draft", label: "Draft", tone: "blue" as const },
  { id: "paused", label: "Paused", tone: "orange" as const },
] as const;