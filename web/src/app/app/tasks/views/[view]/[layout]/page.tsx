"use client";

import { Suspense, useEffect } from "react";
import { useParams, useRouter } from "next/navigation";
import { TasksIndexClient } from "@/app/app/tasks/TasksIndexClient";
import {
  isTaskLayout,
  isTaskView,
  tasksViewPath,
} from "@/lib/crm/tasksPaths";

function TasksViewsInner() {
  const params = useParams<{ view: string; layout: string }>();
  const router = useRouter();
  const viewParam = params?.view ?? "all";
  const layoutParam = params?.layout ?? "board";

  const valid = isTaskView(viewParam) && isTaskLayout(layoutParam);

  useEffect(() => {
    if (!valid) {
      router.replace(tasksViewPath("all", "board"));
    }
  }, [valid, router]);

  if (!valid) {
    return <p className="p-6 text-sm text-text-muted">Redirecting…</p>;
  }

  return (
    <TasksIndexClient view={viewParam} layout={layoutParam} surface="crm" />
  );
}

export default function TasksViewsPage() {
  return (
    <Suspense
      fallback={<p className="p-6 text-sm text-text-muted">Loading tasks…</p>}
    >
      <TasksViewsInner />
    </Suspense>
  );
}