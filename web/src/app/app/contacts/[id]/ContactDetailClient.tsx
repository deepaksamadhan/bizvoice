"use client";

import Link from "next/link";
import { useParams, usePathname, useRouter, useSearchParams } from "next/navigation";
import { useEffect, useMemo, useState } from "react";
import {
  ActivityComposerDock,
  ActivityTimeline,
  CatchUpPanel,
  RecordCallsPanel,
  RecordDetailShell,
  RecordTabs,
  type ComposerType,
  type RecordCall,
} from "@/components/crm";
import { deleteContact } from "@/lib/api/crm";
import { enrichContact } from "@/lib/api/google";
import { useAuth } from "@/lib/auth/AuthProvider";
import { errMessage } from "@/lib/crm/format";
import { useContactRecord } from "@/lib/crm/useContactRecord";
import { useOutboundDial } from "@/lib/crm/useOutboundDial";
import { ContactKeyInfo } from "./ContactKeyInfo";
import { ContactProfile } from "./ContactProfile";
import { ContactSidebar } from "./ContactSidebar";

type CenterTab = "catchup" | "activities" | "calls";

export default function ContactDetailPage() {
  const id = useParams<{ id: string }>()?.id;
  const router = useRouter();
  const pathname = usePathname();
  const search = useSearchParams();
  const { ready, tenantId } = useAuth();
  const record = useContactRecord(id, tenantId, ready && Boolean(tenantId));
  const { contact, error, setError, actions, reload } = record;
  const dialer = useOutboundDial();
  const [composer, setComposer] = useState<ComposerType | null>(null);
  const [emailDraft, setEmailDraft] = useState<{ subject?: string; body?: string } | null>(null);
  const [selectedCallId, setSelectedCallId] = useState<string | null>(null);

  const tabParam = search.get("tab");
  const tab: CenterTab =
    tabParam === "activities" || tabParam === "calls" ? tabParam : "catchup";
  const setTab = (next: string) => {
    const params = new URLSearchParams(search.toString());
    params.set("tab", next);
    router.replace(`${pathname}?${params.toString()}`, { scroll: false });
  };

  const { loadInsights } = record;
  useEffect(() => {
    if (tab === "catchup" && contact) void loadInsights();
  }, [tab, contact, loadInsights]);

  const callsById = useMemo(
    () => Object.fromEntries(record.calls.map((c) => [c.id, c as RecordCall])),
    [record.calls],
  );
  const openTasks = record.tasks.filter(
    (t) =>
      t.status === "not_started" ||
      t.status === "in_progress" ||
      t.status === "waiting" ||
      t.status === "open",
  );

  if (!contact) {
    return error ? (
      <p className="rounded-[6px] border border-alert/30 bg-alert-soft px-4 py-3 text-sm text-alert">
        {error}
      </p>
    ) : (
      <p className="text-sm text-text-muted">Loading contact…</p>
    );
  }

  const name = contact.full_name || contact.email || contact.phone_e164 || "Contact";
  const hasPrimaryCompany = contact.companies?.some((c) => c.is_primary);
  const associatedCount = (hasPrimaryCompany ? 1 : 0) + record.deals.length;

  async function dial() {
    if (!contact?.phone_e164) return;
    await dialer.dial(contact.phone_e164, {
      purpose: "contact_callback",
      metadata: { contact_id: contact.id, source: "contact_record" },
      onUpdate: async (callId) => {
        if (callId) setSelectedCallId(callId);
        await Promise.all([reload.calls(), reload.timeline()]);
      },
    });
  }

  async function onEnrich() {
    if (!id) return;
    try {
      const result = await enrichContact(id);
      await reload.contact();
      setError(result.enriched.length ? null : "Nothing new to enrich for this contact.");
    } catch (err) {
      setError(errMessage(err, "Enrich failed"));
    }
  }

  async function onDelete() {
    if (!id || !window.confirm(`Delete ${name}? This cannot be undone.`)) return;
    try {
      await deleteContact(id);
      router.push("/app/contacts");
    } catch (err) {
      setError(errMessage(err, "Delete failed"));
    }
  }

  const banner = error || dialer.error;

  return (
    <div className="space-y-4 pb-24">
      {banner ? (
        <p className="rounded-[6px] border border-alert/30 bg-alert-soft px-4 py-3 text-sm text-alert">
          {banner}
        </p>
      ) : null}
      {dialer.notice ? (
        <p className="rounded-[6px] border border-green/30 bg-green-soft px-4 py-3 text-sm text-text">
          {dialer.notice}{" "}
          <Link href="/app/voice" className="text-primary underline">
            Open live calls
          </Link>
        </p>
      ) : null}

      <RecordDetailShell
        profile={
          <>
            <ContactProfile
              contact={contact}
              name={name}
              dialBusy={dialer.busy}
              onCompose={(type) => {
                if (type === "email") setEmailDraft(null);
                setComposer(type);
              }}
              onEnrich={() => void onEnrich()}
              onDelete={() => void onDelete()}
            />
            <ContactKeyInfo record={record} />
          </>
        }
        activity={
          <div className="space-y-4">
            <RecordTabs
              tabs={[
                { id: "catchup", label: "Catch-up" },
                { id: "activities", label: "Activities" },
                { id: "calls", label: "Calls", count: record.calls.length },
              ]}
              active={tab}
              onChange={setTab}
            />
            {tab === "catchup" ? (
              <CatchUpPanel
                data={record.insights}
                loading={record.insightsLoading}
                refreshing={record.insightsRefreshing}
                onRefresh={() => void actions.refreshInsights().catch(() => undefined)}
                onAsk={actions.askInsights}
                onCreateEmail={(draft) => {
                  setEmailDraft(draft);
                  setComposer("email");
                }}
                openTasks={openTasks}
                meetings={record.meetings}
                onToggleTask={(t) => void actions.toggleTask(t).catch(() => undefined)}
              />
            ) : tab === "activities" ? (
              <ActivityTimeline
                items={record.timeline.items}
                counts={record.timeline.counts}
                total={record.timeline.total}
                filter={record.filter}
                onFilterChange={record.setFilter}
                loading={record.timelineLoading}
                hasMore={Boolean(record.timeline.next_before)}
                loadingMore={record.loadingMore}
                onLoadMore={() => void record.loadMore()}
                onEdit={actions.editActivity}
                onDelete={actions.deleteActivity}
                tasks={record.tasks}
                onToggleTask={(t) => void actions.toggleTask(t).catch(() => undefined)}
                callsById={callsById}
                onRefreshCalls={() => void reload.calls()}
              />
            ) : (
              <RecordCallsPanel
                calls={record.calls}
                selectedId={selectedCallId}
                onSelect={setSelectedCallId}
                onRefresh={() => void reload.calls()}
                emptyLabel="No voice calls matched this contact's phone yet."
                layout="stack"
              />
            )}
          </div>
        }
        associations={<ContactSidebar record={record} />}
      />

      <ActivityComposerDock
        type={composer}
        onClose={() => setComposer(null)}
        recordName={name}
        associatedCount={associatedCount}
        defaultEmail={contact.email}
        phone={contact.phone_e164}
        dialBusy={dialer.busy}
        dialNotice={dialer.notice}
        emailDraft={emailDraft}
        members={record.members.map((m) => ({
          user_id: m.user_id,
          label: m.full_name || m.email,
        }))}
        onDial={dial}
        onNote={actions.logNote}
        onEmail={async (v) => {
          await actions.logEmail(v);
          if (v.openMailApp && v.to) {
            const qs = new URLSearchParams({ subject: v.subject, body: v.body });
            window.location.href = `mailto:${v.to}?${qs.toString().replace(/\+/g, "%20")}`;
          }
        }}
        onLogCall={actions.logCall}
        onTask={actions.createTask}
        onMeeting={actions.createMeeting}
      />
    </div>
  );
}
