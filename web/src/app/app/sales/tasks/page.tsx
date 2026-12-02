"use client";

import { Suspense, useEffect } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import {
  isTaskLayout,
  isTaskView,
  tasksViewPath,
  taskViewTypeToLayout,
  type TaskLayoutId,
  type TaskViewId,
} from "@/lib/crm/tasksPaths";

/** Sales Tasks tab → HubSpot-style `/app/sales/tasks/views/{view}/{list|board}` */
function SalesTasksRedirectInner() {
  const router = useRouter();
  const searchParams = useSearchParams();

  useEffect(() => {
    const rawView = searchParams.get("view") || "all";
    const rawLayout =
      searchParams.get("layout") === "board"
        ? "board"
        : searchParams.get("layout") === "table"
          ? "list"
          : "board";
    const view: TaskViewId = isTaskView(rawView) ? rawView : "all";
    const layout: TaskLayoutId = isTaskLayout(rawLayout)
      ? rawLayout
      : taskViewTypeToLayout("board");
    const create = searchParams.get("create") === "1";
    router.replace(
      tasksViewPath(view, layout, { create, surface: "sales" }),
    );
  }, [router, searchParams]);

  return <p className="p-6 text-sm text-text-muted">Loading tasks…</p>;
}

export default function SalesTasksPage() {
  return (
    <Suspense
      fallback={<p className="p-6 text-sm text-text-muted">Loading tasks…</p>}
    >
      <SalesTasksRedirectInner />
    </Suspense>
  );
}