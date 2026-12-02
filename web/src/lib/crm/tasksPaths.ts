/** HubSpot-style Tasks index paths: /views/{view}/{list|board} */

export const TASK_VIEWS = [
  "all",
  "due_today",
  "overdue",
  "upcoming",
  "completed",
] as const;
export type TaskViewId = (typeof TASK_VIEWS)[number];

export const TASK_VIEW_LABELS: Record<TaskViewId, string> = {
  all: "All tasks",
  due_today: "Due today",
  overdue: "Overdue",
  upcoming: "Upcoming",
  completed: "Completed",
};

export const TASK_LAYOUTS = ["list", "board"] as const;
export type TaskLayoutId = (typeof TASK_LAYOUTS)[number];

export type TasksSurface = "crm" | "sales";

export function isTaskView(value: string): value is TaskViewId {
  return (TASK_VIEWS as readonly string[]).includes(value);
}

export function isTaskLayout(value: string): value is TaskLayoutId {
  return (TASK_LAYOUTS as readonly string[]).includes(value);
}

export function tasksRoot(surface: TasksSurface = "crm"): string {
  return surface === "sales" ? "/app/sales/tasks" : "/app/tasks";
}

export function tasksViewPath(
  view: TaskViewId = "all",
  layout: TaskLayoutId = "board",
  opts?: { create?: boolean; surface?: TasksSurface },
): string {
  const root = tasksRoot(opts?.surface ?? "crm");
  const base = `${root}/views/${view}/${layout}`;
  if (opts?.create) return `${base}?create=1`;
  return base;
}

export function taskDetailPath(id: string, _surface: TasksSurface = "crm"): string {
  void _surface;
  return `/app/tasks/${id}`;
}

export function layoutToTaskViewType(layout: TaskLayoutId): "table" | "board" {
  return layout === "board" ? "board" : "table";
}

export function taskViewTypeToLayout(
  viewType: "table" | "board",
): TaskLayoutId {
  return viewType === "board" ? "board" : "list";
}

export const TASK_TABLE_COLUMNS = [
  { id: "title", label: "Task Title", defaultOn: true },
  { id: "stage", label: "Task stage", defaultOn: true },
  { id: "type", label: "Task type", defaultOn: true },
  { id: "due", label: "Due date", defaultOn: true },
  { id: "contacts", label: "Contacts", defaultOn: true },
  { id: "companies", label: "Companies", defaultOn: true },
  { id: "deals", label: "Deals", defaultOn: true },
  { id: "assignee", label: "Assigned to", defaultOn: true },
  { id: "priority", label: "Priority", defaultOn: false },
  { id: "queue", label: "Queue", defaultOn: false },
] as const;

export type TaskColumnId = (typeof TASK_TABLE_COLUMNS)[number]["id"];
