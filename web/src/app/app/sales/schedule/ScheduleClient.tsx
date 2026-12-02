"use client";

import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import FullCalendar from "@fullcalendar/react";
import dayGridPlugin from "@fullcalendar/react/daygrid";
import timeGridPlugin from "@fullcalendar/react/timegrid";
import interactionPlugin from "@fullcalendar/react/interaction";
import { ApiError } from "@/lib/api/client";
import { listTasks, type CrmTaskItem } from "@/lib/api/crm";
import {
  createCalendarEvent,
  listCalendarEvents,
  type CalendarEventItem,
} from "@/lib/api/platform";
import { useAuth } from "@/lib/auth/AuthProvider";

type SideMode = "upcoming" | "past" | "followups";
type CalMode = "day" | "week" | "month";

const CAL_TO_VIEW = {
  day: "timeGridDay",
  week: "timeGridWeek",
  month: "dayGridMonth",
} as const;

function errMessage(err: unknown, fallback: string): string {
  if (err instanceof ApiError) return err.message || fallback;
  if (err instanceof Error && err.message) return err.message;
  return fallback;
}

function isMeetingLike(e: CalendarEventItem): boolean {
  const t = `${e.title} ${e.description ?? ""}`.toLowerCase();
  return (
    t.includes("meeting") ||
    t.includes("call") ||
    e.contact_phone != null ||
    e.status === "scheduled"
  );
}

export default function SalesSchedulePage() {
  const { ready, tenantId } = useAuth();
  const router = useRouter();
  const searchParams = useSearchParams();

  const sideParam = (searchParams.get("side") || "upcoming") as SideMode;
  const calParam = (searchParams.get("cal") || "week") as CalMode;
  const side: SideMode =
    sideParam === "past" || sideParam === "followups" ? sideParam : "upcoming";
  const cal: CalMode =
    calParam === "day" || calParam === "month" ? calParam : "week";

  const [items, setItems] = useState<CalendarEventItem[]>([]);
  const [tasks, setTasks] = useState<CrmTaskItem[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [hideWeekends, setHideWeekends] = useState(true);
  const [keyFilter, setKeyFilter] = useState({
    meetings: true,
    calendar: true,
    tasks: true,
  });
  const [meetingOpen, setMeetingOpen] = useState(false);
  const [meetingTitle, setMeetingTitle] = useState("");
  const [meetingStart, setMeetingStart] = useState("");
  const [meetingEnd, setMeetingEnd] = useState("");
  const [saving, setSaving] = useState(false);

  const view = CAL_TO_VIEW[cal];

  const patchParams = useCallback(
    (patch: { side?: SideMode; cal?: CalMode }) => {
      const qs = new URLSearchParams(searchParams.toString());
      if (patch.side) qs.set("side", patch.side);
      if (patch.cal) qs.set("cal", patch.cal);
      router.replace(`/app/sales/schedule?${qs.toString()}`);
    },
    [router, searchParams],
  );

  const load = useCallback(async () => {
    try {
      const [evRes, taskRes] = await Promise.all([
        listCalendarEvents(),
        listTasks({ view: "all", status: "open", limit: 100 }).catch(() => ({
          items: [] as CrmTaskItem[],
        })),
      ]);
      setItems(evRes.items ?? []);
      setTasks(taskRes.items ?? []);
      setError(null);
    } catch (err) {
      setItems([]);
      setError(errMessage(err, "Failed to load schedule"));
    }
  }, []);

  useEffect(() => {
    if (!ready || !tenantId) return;
    void load();
  }, [ready, tenantId, load]);

  useEffect(() => {
    if (searchParams.get("view") === "followups") {
      patchParams({ side: "followups" });
    }
  }, [searchParams, patchParams]);

  const now = Date.now();
  const fourteenDaysAgo = now - 14 * 86_400_000;

  const upcoming = useMemo(
    () =>
      items.filter((e) =>
        e.starts_at ? new Date(e.starts_at).getTime() >= now - 3600_000 : false,
      ),
    [items, now],
  );
  const past = useMemo(
    () =>
      items.filter((e) =>
        e.starts_at ? new Date(e.starts_at).getTime() < now - 3600_000 : false,
      ),
    [items, now],
  );

  const followups = useMemo(() => {
    const recentPast = past.filter((e) => {
      if (!e.starts_at) return false;
      const t = new Date(e.starts_at).getTime();
      return t >= fourteenDaysAgo && t < now;
    });
    const completedTitles = new Set(
      tasks
        .filter((t) => t.status === "completed")
        .map((t) => t.title.toLowerCase()),
    );
    return recentPast.filter(
      (e) => !completedTitles.has(`follow-up: ${e.title}`.toLowerCase()),
    );
  }, [past, tasks, fourteenDaysAgo, now]);

  const filteredCalendarEvents = useMemo(() => {
    if (!keyFilter.meetings && !keyFilter.calendar) return [];
    if (keyFilter.meetings && keyFilter.calendar) return items;
    return items.filter((e) => {
      const meeting = isMeetingLike(e);
      if (keyFilter.meetings) return meeting;
      return !meeting;
    });
  }, [items, keyFilter]);

  const calendarFcEvents = useMemo(() => {
    const fromCal = (keyFilter.meetings || keyFilter.calendar
      ? filteredCalendarEvents
      : []
    ).map((e) => ({
      id: `cal-${e.id}`,
      title: e.title,
      start: e.starts_at || undefined,
      end: e.ends_at || undefined,
      backgroundColor: isMeetingLike(e) ? "#2563eb" : "#64748b",
    }));

    const fromTasks = keyFilter.tasks
      ? tasks
          .filter((t) => t.due_at && t.status !== "completed")
          .map((t) => {
            const start = t.due_at!;
            const hasTime = start.includes("T") && !start.endsWith("T00:00:00");
            return {
              id: `task-${t.id}`,
              title: `Task: ${t.title}`,
              start,
              end: hasTime ? undefined : start,
              allDay: !hasTime,
              backgroundColor: "#0d9488",
            };
          })
      : [];

    return [...fromCal, ...fromTasks];
  }, [filteredCalendarEvents, keyFilter, tasks]);

  async function onScheduleMeeting() {
    if (!meetingTitle.trim() || !meetingStart) return;
    setSaving(true);
    try {
      await createCalendarEvent({
        title: meetingTitle.trim(),
        starts_at: new Date(meetingStart).toISOString(),
        ends_at: meetingEnd
          ? new Date(meetingEnd).toISOString()
          : undefined,
      });
      setMeetingOpen(false);
      setMeetingTitle("");
      setMeetingStart("");
      setMeetingEnd("");
      await load();
    } catch (err) {
      setError(errMessage(err, "Could not schedule meeting"));
    } finally {
      setSaving(false);
    }
  }

  function exportUpcomingCsv() {
    const rows = [
      ["title", "starts_at", "ends_at", "status"],
      ...upcoming.map((e) => [
        e.title,
        e.starts_at ?? "",
        e.ends_at ?? "",
        e.status,
      ]),
    ];
    const csv = rows
      .map((r) =>
        r.map((c) => `"${String(c).replace(/"/g, '""')}"`).join(","),
      )
      .join("\n");
    const blob = new Blob([csv], { type: "text/csv" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "upcoming-meetings.csv";
    a.click();
    URL.revokeObjectURL(url);
  }

  function exportIcsStub() {
    const ics = [
      "BEGIN:VCALENDAR",
      "VERSION:2.0",
      "PRODID:-//BizVoice//Sales Schedule//EN",
      ...upcoming.slice(0, 50).flatMap((e) => [
        "BEGIN:VEVENT",
        `SUMMARY:${e.title}`,
        e.starts_at ? `DTSTART:${e.starts_at.replace(/[-:]/g, "").split(".")[0]}Z` : "",
        e.ends_at ? `DTEND:${e.ends_at.replace(/[-:]/g, "").split(".")[0]}Z` : "",
        "END:VEVENT",
      ]),
      "END:VCALENDAR",
    ].join("\r\n");
    const blob = new Blob([ics], { type: "text/calendar" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "upcoming.ics";
    a.click();
    URL.revokeObjectURL(url);
  }

  const sideList =
    side === "upcoming"
      ? upcoming
      : side === "past"
        ? past
        : followups;

  const tz =
    Intl.DateTimeFormat().resolvedOptions().timeZone || "local timezone";

  return (
    <div className="flex min-h-[560px] border-t border-line">
      <aside className="w-56 shrink-0 border-r border-line bg-white p-3">
        {(
          [
            ["upcoming", `Upcoming meetings (${upcoming.length})`],
            ["past", `Past meetings (${past.length})`],
            ["followups", `Follow-ups (${followups.length})`],
          ] as const
        ).map(([id, label]) => (
          <button
            key={id}
            type="button"
            onClick={() => patchParams({ side: id })}
            className={`mb-1 block w-full rounded-[6px] px-2.5 py-2 text-left text-sm ${
              side === id ? "bg-bg-muted font-semibold" : "text-text-muted"
            }`}
          >
            {label}
          </button>
        ))}
        <p className="mt-3 text-[11px] text-text-soft">
          {side === "followups"
            ? "Past meetings in the last 14 days without a completed follow-up task."
            : "Follow-up opportunities remain for 14 days."}
        </p>
        <ul className="mt-2 max-h-64 space-y-2 overflow-auto text-xs">
          {sideList.slice(0, 20).map((e) => (
            <li key={e.id} className="rounded-[6px] border border-line px-2 py-1.5">
              <p className="font-medium text-text">{e.title}</p>
              <p className="text-text-soft">
                {e.starts_at ? new Date(e.starts_at).toLocaleString() : "—"}
              </p>
              {side === "followups" ? (
                <Link
                  href="/app/sales/tasks/views/all/list?create=1"
                  className="mt-1 inline-block text-[11px] font-medium text-info"
                >
                  Create follow-up task
                </Link>
              ) : null}
            </li>
          ))}
          {!sideList.length ? (
            <li className="text-text-soft">None in this view</li>
          ) : null}
        </ul>
      </aside>

      <div className="min-w-0 flex-1 p-4">
        <div className="mb-3 flex flex-wrap items-center gap-2">
          <button
            type="button"
            className="rounded-full border border-line px-3 py-1.5 text-xs"
            onClick={() => patchParams({ cal: "day" })}
          >
            Today
          </button>
          <select
            className="rounded-full border border-line px-3 py-1.5 text-xs"
            value={cal}
            onChange={(e) =>
              patchParams({ cal: e.target.value as CalMode })
            }
          >
            <option value="day">Day</option>
            <option value="week">Week</option>
            <option value="month">Month</option>
          </select>
          <details className="relative">
            <summary className="cursor-pointer list-none rounded-full border border-line px-3 py-1.5 text-xs">
              Key ▾
            </summary>
            <div className="absolute z-10 mt-1 w-48 rounded-[8px] border border-line bg-white p-2 shadow-sm">
              {(
                [
                  ["meetings", "HubSpot meetings"],
                  ["calendar", "Calendar events"],
                  ["tasks", "All tasks"],
                ] as const
              ).map(([id, label]) => (
                <label
                  key={id}
                  className="flex items-center gap-2 px-1 py-1 text-xs"
                >
                  <input
                    type="checkbox"
                    checked={keyFilter[id]}
                    onChange={(e) =>
                      setKeyFilter((k) => ({ ...k, [id]: e.target.checked }))
                    }
                  />
                  {label}
                </label>
              ))}
            </div>
          </details>
          <label className="flex items-center gap-2 text-xs text-text-muted">
            <input
              type="checkbox"
              checked={hideWeekends}
              onChange={(e) => setHideWeekends(e.target.checked)}
            />
            Hide weekends
          </label>
          <span className="text-xs text-text-soft">{tz}</span>
          <details className="relative ml-auto">
            <summary className="cursor-pointer list-none rounded-full border border-line px-3 py-1.5 text-xs">
              Actions ⋯
            </summary>
            <div className="absolute right-0 z-10 mt-1 w-52 rounded-[8px] border border-line bg-white p-2 shadow-sm">
              <Link
                href="/app/calendar"
                className="block rounded-[6px] px-2 py-1.5 text-xs hover:bg-bg-muted"
              >
                Open full calendar
              </Link>
              <button
                type="button"
                className="block w-full rounded-[6px] px-2 py-1.5 text-left text-xs hover:bg-bg-muted"
                onClick={exportIcsStub}
              >
                Export ICS (upcoming)
              </button>
              <button
                type="button"
                className="block w-full rounded-[6px] px-2 py-1.5 text-left text-xs hover:bg-bg-muted"
                onClick={exportUpcomingCsv}
              >
                Export CSV (upcoming)
              </button>
            </div>
          </details>
          <button
            type="button"
            onClick={() => setMeetingOpen(true)}
            className="rounded-full bg-primary px-3 py-1.5 text-xs font-bold text-white"
          >
            Schedule a meeting
          </button>
        </div>

        {error ? (
          <p className="mb-3 rounded-[6px] border border-orange-soft bg-orange-soft px-3 py-2 text-sm text-orange">
            {error}
          </p>
        ) : null}

        <div className="rounded-[10px] border border-line bg-white p-2">
          <FullCalendar
            plugins={[dayGridPlugin, timeGridPlugin, interactionPlugin]}
            initialView={view}
            key={`${view}-${String(hideWeekends)}-${calendarFcEvents.length}`}
            headerToolbar={{
              left: "prev,next today",
              center: "title",
              right: "",
            }}
            weekends={!hideWeekends}
            height="auto"
            events={calendarFcEvents}
          />
        </div>
      </div>

      {meetingOpen ? (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/30 p-4">
          <div className="w-full max-w-md rounded-[12px] border border-line bg-white p-5 shadow-lg">
            <h3 className="text-sm font-semibold text-text">Schedule a meeting</h3>
            <div className="mt-3 space-y-3 text-sm">
              <label className="block">
                <span className="text-xs text-text-soft">Title</span>
                <input
                  className="mt-1 w-full rounded-[8px] border border-line px-3 py-2"
                  placeholder="Meeting title"
                  value={meetingTitle}
                  onChange={(e) => setMeetingTitle(e.target.value)}
                />
              </label>
              <div className="grid grid-cols-2 gap-2">
                <label className="block">
                  <span className="text-xs text-text-soft">Start</span>
                  <input
                    type="datetime-local"
                    className="mt-1 w-full rounded-[8px] border border-line px-2 py-2"
                    value={meetingStart}
                    onChange={(e) => setMeetingStart(e.target.value)}
                  />
                </label>
                <label className="block">
                  <span className="text-xs text-text-soft">End</span>
                  <input
                    type="datetime-local"
                    className="mt-1 w-full rounded-[8px] border border-line px-2 py-2"
                    value={meetingEnd}
                    onChange={(e) => setMeetingEnd(e.target.value)}
                  />
                </label>
              </div>
            </div>
            <div className="mt-4 flex justify-end gap-2">
              <button
                type="button"
                className="rounded-full border border-line px-4 py-2 text-sm"
                onClick={() => setMeetingOpen(false)}
              >
                Cancel
              </button>
              <button
                type="button"
                disabled={saving || !meetingTitle.trim() || !meetingStart}
                className="rounded-full bg-primary px-4 py-2 text-sm font-bold text-white disabled:opacity-40"
                onClick={() => void onScheduleMeeting()}
              >
                {saving ? "Scheduling…" : "Schedule meeting"}
              </button>
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
}