"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { motion } from "framer-motion";
import {
  ArrowRight,
  CalendarDays,
  PhoneCall,
  Sparkles,
  UserPlus,
  Users,
} from "lucide-react";
import { DayAtGlance } from "@/components/crm";
import { ApiError } from "@/lib/api/client";
import { listTasks } from "@/lib/api/crm";
import { getAnalyticsSummary, type AnalyticsSummary } from "@/lib/api/platform";
import { useAuth } from "@/lib/auth/AuthProvider";

function errMessage(err: unknown, fallback: string): string {
  if (err instanceof ApiError) return err.message || fallback;
  if (err instanceof Error && err.message) return err.message;
  return fallback;
}

function greetingForHour(h: number): string {
  if (h < 12) return "Good morning";
  if (h < 17) return "Good afternoon";
  return "Good evening";
}

export default function DashboardPage() {
  const { ready, tenantId, user } = useAuth();
  const [summary, setSummary] = useState<AnalyticsSummary | null>(null);
  const [tasksDueToday, setTasksDueToday] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [greeting, setGreeting] = useState("Hello");

  const load = useCallback(async () => {
    try {
      const [body, dueToday] = await Promise.all([
        getAnalyticsSummary(7),
        listTasks({ view: "due_today", limit: 100 }).catch(() => ({ items: [] })),
      ]);
      setSummary(body);
      setTasksDueToday(dueToday.items?.length ?? 0);
      setError(null);
    } catch (err) {
      setSummary(null);
      setError(errMessage(err, "Could not load CRM summary"));
    }
  }, []);

  useEffect(() => {
    setGreeting(greetingForHour(new Date().getHours()));
  }, []);

  useEffect(() => {
    if (!ready || !tenantId) return;
    void load();
  }, [ready, tenantId, load]);

  const firstName =
    user?.email?.split("@")[0]?.split(".")[0] ||
    user?.email?.split("@")[0] ||
    "there";
  const displayName =
    firstName.charAt(0).toUpperCase() + firstName.slice(1).toLowerCase();

  const metrics = useMemo(
    () => [
      {
        label: "Contacts created",
        value: summary?.contacts ?? 0,
        hint: "In selected period",
      },
      {
        label: "Voice calls",
        value: summary?.calls.total ?? 0,
        hint: `${summary?.calls.completed ?? 0} completed`,
      },
      {
        label: "Open pipeline",
        value: `$${summary?.modules.deals_open ?? 0}`,
        hint: "Open deals count",
      },
    ],
    [summary],
  );

  return (
    <div className="space-y-6 pb-8">
      <div className="flex flex-col gap-2 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <p className="text-sm font-semibold text-text-muted">
            {greeting}, {displayName}
          </p>
          <h1 className="display mt-1 text-[20px] font-medium tracking-tight text-text md:text-[22px]">
            Your setup steps are ready to help you build.
          </h1>
        </div>
        <Link
          href="/app/voice"
          className="inline-flex items-center gap-2 rounded-full bg-primary px-4 py-2.5 text-sm font-bold text-white shadow-[var(--shadow)]"
        >
          <PhoneCall className="h-4 w-4" />
          Open Calls
        </Link>
      </div>

      {error ? (
        <p className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900">
          {error}
        </p>
      ) : null}

      <div className="grid gap-5 lg:grid-cols-[1fr_320px]">
        <div className="space-y-4">
          <motion.div
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            className="card flex flex-col gap-4 p-5 sm:flex-row sm:items-center sm:justify-between"
          >
            <div className="flex items-start gap-3">
              <span className="inline-flex h-11 w-11 items-center justify-center rounded-2xl bg-sky-100 text-sky-700">
                <Users className="h-5 w-5" />
              </span>
              <div>
                <p className="text-base font-bold text-text">Create a new contact</p>
                <p className="mt-0.5 text-sm text-text-muted">
                  Add people from calls, WhatsApp, or manual entry.
                </p>
              </div>
            </div>
            <Link
              href="/app/contacts?create=1"
              className="inline-flex shrink-0 items-center justify-center rounded-full bg-primary px-4 py-2 text-sm font-normal text-white"
            >
              Create contact
            </Link>
          </motion.div>

          <motion.div
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: 0.05 }}
            className="card flex flex-col gap-4 p-5 sm:flex-row sm:items-center sm:justify-between"
          >
            <div className="flex items-start gap-3">
              <span className="inline-flex h-11 w-11 items-center justify-center rounded-2xl bg-violet-100 text-violet-700">
                <UserPlus className="h-5 w-5" />
              </span>
              <div>
                <p className="text-base font-bold text-text">Create a lead</p>
                <p className="mt-0.5 text-sm text-text-muted">
                  Capture interest from the voice agent and qualify next.
                </p>
              </div>
            </div>
            <Link
              href="/app/leads?create=1"
              className="inline-flex shrink-0 items-center justify-center rounded-full bg-primary px-4 py-2 text-sm font-normal text-white"
            >
              Create lead
            </Link>
          </motion.div>

          <div>
            <h2 className="mb-3 text-sm font-bold text-text">
              Add more to your homepage
            </h2>
            <div className="grid gap-3 sm:grid-cols-3">
              <Link
                href="/app/integrations"
                className="card-hover rounded-2xl border border-line bg-white p-4"
              >
                <CalendarDays className="h-5 w-5 text-primary" />
                <p className="mt-3 text-sm font-bold text-text">Meeting prep</p>
                <p className="mt-1 text-xs text-text-muted">
                  Connect Google Calendar to log meetings.
                </p>
                <span className="mt-3 inline-flex items-center gap-1 text-xs font-bold text-primary">
                  Connect calendar <ArrowRight className="h-3.5 w-3.5" />
                </span>
              </Link>
              <Link
                href="/app/integrations"
                className="card-hover rounded-2xl border border-line bg-white p-4"
              >
                <Sparkles className="h-5 w-5 text-violet" />
                <p className="mt-3 text-sm font-bold text-text">Richer contacts</p>
                <p className="mt-1 text-xs text-text-muted">
                  Turn on enrichment to fill missing details.
                </p>
                <span className="mt-3 inline-flex items-center gap-1 text-xs font-bold text-primary">
                  Open integrations <ArrowRight className="h-3.5 w-3.5" />
                </span>
              </Link>
              <Link
                href="/app/inbox"
                className="card-hover rounded-2xl border border-line bg-white p-4"
              >
                <PhoneCall className="h-5 w-5 text-green" />
                <p className="mt-3 text-sm font-bold text-text">Inbox follow-ups</p>
                <p className="mt-1 text-xs text-text-muted">
                  Review conversations and call follow-ups.
                </p>
                <span className="mt-3 inline-flex items-center gap-1 text-xs font-bold text-primary">
                  Open inbox <ArrowRight className="h-3.5 w-3.5" />
                </span>
              </Link>
            </div>
          </div>
        </div>

        <DayAtGlance
          overview={{
            meetings: 0,
            tasks: tasksDueToday,
            activities: summary?.calls.total ?? 0,
          }}
          metrics={metrics}
          meetingsNote="Connect Google Calendar from Integrations to sync meetings."
          tasksNote={
            tasksDueToday
              ? `${tasksDueToday} task${tasksDueToday === 1 ? "" : "s"} due today.`
              : "No tasks due today."
          }
          dealsNote={`${summary?.modules.deals_open ?? 0} open deals in CRM.`}
        />
      </div>
    </div>
  );
}
