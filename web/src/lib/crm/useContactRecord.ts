"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  askContactInsights,
  createContactActivity,
  createContactMeeting,
  createTask,
  deleteContactActivity,
  deleteContactAttachment,
  downloadContactAttachment,
  getContact,
  getContactInsights,
  getContactTimeline,
  linkContactCompany,
  listContactAttachments,
  listContactCalls,
  listContactMeetings,
  listContactTasks,
  listTenantMembers,
  refreshContactInsights,
  unlinkContactCompany,
  updateContact,
  updateContactActivity,
  updateContactCompanyLink,
  updateContactTask,
  uploadContactAttachment,
  type ContactAttachment,
  type ContactCallItem,
  type ContactDetail,
  type ContactInsightsResponse,
  type ContactMeeting,
  type ContactUpdatePayload,
  type CrmTaskItem,
  type TenantMember,
  type TimelineCategory,
  type TimelineItem,
  type TimelinePage,
} from "@/lib/api/crm";
import { getContactFormDef, type CrmFormField } from "@/lib/api/crmViews";
import { listDeals, listLeads, listPipelines, type DealItem, type LeadItem, type PipelineItem } from "@/lib/api/sales";
import { listSupportTickets, type SupportTicket } from "@/lib/api/support";
import type { TimelineFilter } from "@/components/crm/record/ActivityTimeline";
import { errMessage } from "@/lib/crm/format";

const PAGE_SIZE = 50;
const EMPTY_PAGE: TimelinePage = { items: [], next_before: null, counts: {}, total: 0 };

function typesFor(filter: TimelineFilter): TimelineCategory[] | undefined {
  return filter === "all" ? undefined : [filter];
}

/**
 * Data + mutations for the HubSpot-style contact record. Loads the core record
 * in parallel, insights lazily, and refreshes only the slice a mutation touches.
 */
export function useContactRecord(id: string | undefined, tenantId: string | null, enabled: boolean) {
  const [contact, setContact] = useState<ContactDetail | null>(null);
  const [timeline, setTimeline] = useState<TimelinePage>(EMPTY_PAGE);
  const [filter, setFilterState] = useState<TimelineFilter>("all");
  const [timelineLoading, setTimelineLoading] = useState(true);
  const [loadingMore, setLoadingMore] = useState(false);
  const [tasks, setTasks] = useState<CrmTaskItem[]>([]);
  const [meetings, setMeetings] = useState<ContactMeeting[]>([]);
  const [calls, setCalls] = useState<ContactCallItem[]>([]);
  const [deals, setDeals] = useState<DealItem[]>([]);
  const [leads, setLeads] = useState<LeadItem[]>([]);
  const [tickets, setTickets] = useState<SupportTicket[]>([]);
  const [pipelines, setPipelines] = useState<PipelineItem[]>([]);
  const [attachments, setAttachments] = useState<ContactAttachment[]>([]);
  const [members, setMembers] = useState<TenantMember[]>([]);
  const [formFields, setFormFields] = useState<CrmFormField[]>([]);
  const [insights, setInsights] = useState<ContactInsightsResponse | null>(null);
  const [insightsLoading, setInsightsLoading] = useState(false);
  const [insightsRefreshing, setInsightsRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const filterRef = useRef<TimelineFilter>("all");

  const safe = useCallback(<T,>(p: Promise<T>, fallback: T) => p.catch(() => fallback), []);

  const reloadContact = useCallback(async () => {
    if (!id) return;
    setContact(await getContact(id));
  }, [id]);

  const reloadTimeline = useCallback(
    async (f: TimelineFilter = filterRef.current) => {
      if (!id) return;
      setTimeline(await getContactTimeline(id, { types: typesFor(f), limit: PAGE_SIZE }));
      setTimelineLoading(false);
    },
    [id],
  );

  const reloadTasks = useCallback(async () => {
    if (id) setTasks((await safe(listContactTasks(id), { items: [] })).items);
  }, [id, safe]);

  const reloadMeetings = useCallback(async () => {
    if (id) setMeetings((await safe(listContactMeetings(id), { items: [] })).items);
  }, [id, safe]);

  const reloadCalls = useCallback(async () => {
    if (id) setCalls((await safe(listContactCalls(id), { items: [] })).items);
  }, [id, safe]);

  const reloadDeals = useCallback(async () => {
    if (id) setDeals((await safe(listDeals({ contact_id: id }), { items: [] })).items);
  }, [id, safe]);

  const reloadTickets = useCallback(async () => {
    if (id) setTickets((await safe(listSupportTickets({ contact_id: id }), { items: [] })).items);
  }, [id, safe]);

  const reloadAttachments = useCallback(async () => {
    if (id) setAttachments((await safe(listContactAttachments(id), { items: [] })).items);
  }, [id, safe]);

  useEffect(() => {
    if (!enabled || !id) return;
    let cancelled = false;
    void (async () => {
      try {
        const [c, tl] = await Promise.all([
          getContact(id),
          getContactTimeline(id, { types: typesFor(filterRef.current), limit: PAGE_SIZE }),
        ]);
        if (cancelled) return;
        setContact(c);
        setTimeline(tl);
        setTimelineLoading(false);
        setError(null);
      } catch (err) {
        if (!cancelled) setError(errMessage(err, "Failed to load contact"));
        return;
      }
      const [t, m, cl, d, l, tk, p, a, mem, form] = await Promise.all([
        safe(listContactTasks(id), { items: [] }),
        safe(listContactMeetings(id), { items: [] }),
        safe(listContactCalls(id), { items: [] }),
        safe(listDeals({ contact_id: id }), { items: [] }),
        safe(listLeads({ contact_id: id }), { items: [] }),
        safe(listSupportTickets({ contact_id: id }), { items: [] }),
        safe(listPipelines(), { items: [] }),
        safe(listContactAttachments(id), { items: [] }),
        tenantId ? safe(listTenantMembers(tenantId), { items: [] }) : Promise.resolve({ items: [] }),
        safe(getContactFormDef(), { fields: [] }),
      ]);
      if (cancelled) return;
      setTasks(t.items);
      setMeetings(m.items);
      setCalls(cl.items);
      setDeals(d.items);
      setLeads(l.items);
      setTickets(tk.items);
      setPipelines(p.items);
      setAttachments(a.items);
      setMembers(mem.items);
      setFormFields(form.fields ?? []);
    })();
    return () => {
      cancelled = true;
    };
  }, [enabled, id, tenantId, safe]);

  const setFilter = useCallback(
    (f: TimelineFilter) => {
      filterRef.current = f;
      setFilterState(f);
      setTimelineLoading(true);
      void reloadTimeline(f).catch((err) => setError(errMessage(err, "Timeline failed")));
    },
    [reloadTimeline],
  );

  const loadMore = useCallback(async () => {
    if (!id || !timeline.next_before) return;
    setLoadingMore(true);
    try {
      const page = await getContactTimeline(id, {
        types: typesFor(filterRef.current),
        before: timeline.next_before,
        limit: PAGE_SIZE,
      });
      setTimeline((prev) => ({ ...page, items: [...prev.items, ...page.items] }));
    } finally {
      setLoadingMore(false);
    }
  }, [id, timeline.next_before]);

  const loadInsights = useCallback(async () => {
    if (!id || insights || insightsLoading) return;
    setInsightsLoading(true);
    try {
      setInsights(await getContactInsights(id));
    } catch (err) {
      setError(errMessage(err, "Insights failed"));
    } finally {
      setInsightsLoading(false);
    }
  }, [id, insights, insightsLoading]);

  const run = useCallback(async (fn: () => Promise<unknown>, fallback: string) => {
    try {
      await fn();
      setError(null);
    } catch (err) {
      const message = errMessage(err, fallback);
      setError(message);
      throw new Error(message);
    }
  }, []);

  const actions = useMemo(() => {
    const cid = id ?? "";
    const afterActivity = () => Promise.all([reloadTimeline(), reloadContact()]);
    return {
      saveContact: (patch: ContactUpdatePayload) =>
        run(async () => {
          setContact(await updateContact(cid, patch));
          await reloadTimeline();
        }, "Update failed"),
      logNote: (body: string) =>
        run(async () => {
          await createContactActivity(cid, { activity_type: "note", subject: "Note", body });
          await reloadTimeline();
        }, "Could not save note"),
      logEmail: (v: { to: string; subject: string; body: string }) =>
        run(async () => {
          await createContactActivity(cid, {
            activity_type: "email",
            subject: v.subject || "(no subject)",
            body: v.body,
            metadata: { email_to: v.to, email_direction: "outbound" },
          });
          await afterActivity();
        }, "Could not log email"),
      logCall: (v: { outcome: string; direction: string; body: string }) =>
        run(async () => {
          await createContactActivity(cid, {
            activity_type: "call",
            subject: `Logged ${v.direction} call`,
            body: v.body,
            metadata: { call_outcome: v.outcome, call_direction: v.direction },
          });
          await afterActivity();
        }, "Could not log call"),
      createTask: (v: {
        title: string;
        body?: string;
        due_at?: string;
        priority?: import("@/lib/api/crm").TaskPriority;
        task_type?: import("@/lib/api/crm").TaskType;
        assignee_user_id?: string;
      }) =>
        run(async () => {
          await createTask({
            ...v,
            contact_id: cid,
            associations: [{ object_type: "contact", object_id: cid }],
          });
          await Promise.all([reloadTasks(), reloadTimeline()]);
        }, "Could not create task"),
      toggleTask: (task: CrmTaskItem) =>
        run(async () => {
          await updateContactTask(cid, task.id, {
            status: task.status === "completed" ? "not_started" : "completed",
          });
          await Promise.all([reloadTasks(), reloadTimeline()]);
        }, "Could not update task"),
      createMeeting: (v: Parameters<typeof createContactMeeting>[1]) =>
        run(async () => {
          await createContactMeeting(cid, v);
          await Promise.all([reloadMeetings(), afterActivity()]);
        }, "Could not book meeting"),
      editActivity: (item: TimelineItem, patch: { subject: string | null; body: string | null }) =>
        run(async () => {
          await updateContactActivity(cid, item.id, patch);
          await reloadTimeline();
        }, "Could not edit activity"),
      deleteActivity: (item: TimelineItem) =>
        run(async () => {
          await deleteContactActivity(cid, item.id);
          await reloadTimeline();
        }, "Could not delete activity"),
      linkCompany: (companyId: string, opts: { is_primary: boolean; label: string }) =>
        run(async () => {
          await linkContactCompany(cid, {
            company_id: companyId,
            is_primary: opts.is_primary,
            label: opts.label || undefined,
          });
          await reloadContact();
        }, "Could not associate company"),
      setPrimaryCompany: (companyId: string) =>
        run(async () => {
          await updateContactCompanyLink(cid, companyId, { is_primary: true });
          await reloadContact();
        }, "Could not set primary company"),
      unlinkCompany: (companyId: string) =>
        run(async () => {
          await unlinkContactCompany(cid, companyId);
          await reloadContact();
        }, "Could not remove company"),
      uploadAttachment: (file: File) =>
        run(async () => {
          await uploadContactAttachment(cid, file);
          await reloadAttachments();
        }, "Upload failed"),
      downloadAttachment: (a: ContactAttachment) =>
        run(async () => {
          const blob = await downloadContactAttachment(a);
          const url = URL.createObjectURL(blob);
          const link = document.createElement("a");
          link.href = url;
          link.download = a.filename;
          link.click();
          setTimeout(() => URL.revokeObjectURL(url), 1000);
        }, "Download failed"),
      deleteAttachment: (a: ContactAttachment) =>
        run(async () => {
          await deleteContactAttachment(cid, a.id);
          await reloadAttachments();
        }, "Delete failed"),
      refreshInsights: () =>
        run(async () => {
          setInsightsRefreshing(true);
          try {
            setInsights(await refreshContactInsights(cid));
          } finally {
            setInsightsRefreshing(false);
          }
        }, "Could not generate insights"),
      askInsights: async (question: string) => {
        const res = await askContactInsights(cid, question);
        return { answer: res.answer, sources: res.sources };
      },
    };
  }, [id, run, reloadContact, reloadTimeline, reloadTasks, reloadMeetings, reloadAttachments]);

  return {
    contact,
    setContact,
    error,
    setError,
    timeline,
    timelineLoading,
    filter,
    setFilter,
    loadMore,
    loadingMore,
    tasks,
    meetings,
    calls,
    deals,
    leads,
    tickets,
    pipelines,
    attachments,
    members,
    formFields,
    insights,
    insightsLoading,
    insightsRefreshing,
    loadInsights,
    reload: {
      contact: reloadContact,
      timeline: reloadTimeline,
      calls: reloadCalls,
      deals: reloadDeals,
      tickets: reloadTickets,
    },
    actions,
  };
}

export type ContactRecord = ReturnType<typeof useContactRecord>;
