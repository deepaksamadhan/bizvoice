"use client";

import Link from "next/link";
import { FormEvent, useCallback, useEffect, useState } from "react";
import { PageHeader } from "@/components/PageHeader";
import { StatusPill } from "@/components/StatusPill";
import { ApiError } from "@/lib/api/client";
import {
  getOrganization,
  listOrganizationTenants,
  updateOrganization,
  type OrganizationItem,
  type OrganizationTenant,
} from "@/lib/api/organizations";
import { addMember, listMembers, type MemberItem } from "@/lib/api/rbac";
import { getTenant } from "@/lib/api/tenants";
import { useAuth } from "@/lib/auth/AuthProvider";

function errMessage(err: unknown, fallback: string): string {
  if (err instanceof ApiError) return err.message || fallback;
  if (err instanceof Error && err.message) return err.message;
  return fallback;
}

export default function OrganizationSettingsPage() {
  const { ready, tenantId } = useAuth();
  const [org, setOrg] = useState<OrganizationItem | null>(null);
  const [tenants, setTenants] = useState<OrganizationTenant[]>([]);
  const [members, setMembers] = useState<MemberItem[]>([]);
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [role, setRole] = useState("member");
  const [password, setPassword] = useState("");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const load = useCallback(async (tid: string) => {
    setLoading(true);
    setError(null);
    try {
      const tenant = await getTenant(tid);
      const orgId = tenant.organization_id;
      if (!orgId) {
        setOrg(null);
        setError("This tenant is not linked to an organization.");
        return;
      }
      const [o, t] = await Promise.all([
        getOrganization(orgId),
        listOrganizationTenants(orgId),
      ]);
      setOrg(o);
      setName(o.name);
      setTenants(t.items ?? []);
      try {
        const m = await listMembers(tid);
        setMembers(m.items ?? []);
      } catch {
        setMembers([]);
      }
    } catch (err) {
      setError(errMessage(err, "Failed to load organization"));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (!ready || !tenantId) return;
    void load(tenantId);
  }, [ready, tenantId, load]);

  async function onSaveName(e: FormEvent) {
    e.preventDefault();
    if (!org || !name.trim()) return;
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const updated = await updateOrganization(org.id, { name: name.trim() });
      setOrg(updated);
      setNotice("Organization updated");
    } catch (err) {
      setError(errMessage(err, "Update failed"));
    } finally {
      setBusy(false);
    }
  }

  async function onAddMember(e: FormEvent) {
    e.preventDefault();
    if (!tenantId || !email.trim()) return;
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const res = await addMember(tenantId, {
        email: email.trim(),
        role,
        password: password.trim() || undefined,
      });
      setEmail("");
      setPassword("");
      setNotice(
        res.temporary_password
          ? `Member added. Temporary password (shown once): ${res.temporary_password}`
          : "Member added",
      );
      await load(tenantId);
    } catch (err) {
      setError(errMessage(err, "Add member failed"));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Organization"
        description="Organization profile, workspaces, and team members (M18)."
        actions={
          <Link
            href="/app/settings/access"
            className="inline-flex h-10 items-center rounded-2xl border border-line bg-white px-4 text-sm font-bold text-text"
          >
            Members & roles
          </Link>
        }
      />

      {error ? (
        <div className="rounded-2xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">
          {error}
        </div>
      ) : null}
      {notice ? (
        <div className="rounded-2xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">
          {notice}
        </div>
      ) : null}

      {loading ? (
        <p className="text-sm text-text-muted">Loading organization…</p>
      ) : org ? (
        <>
          <section className="rounded-3xl border border-black/5 bg-white/80 p-5 shadow-sm">
            <h2 className="mb-3 text-sm font-bold uppercase tracking-[0.14em] text-text-soft">
              Profile
            </h2>
            <form onSubmit={onSaveName} className="flex flex-wrap items-end gap-2">
              <label className="block text-xs font-semibold">
                Name
                <input
                  className="mt-1 block h-10 min-w-[240px] rounded-xl border border-black/10 bg-white px-3 text-sm"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                />
              </label>
              <button
                type="submit"
                disabled={busy}
                className="rounded-full bg-primary px-4 py-2 text-sm font-normal text-white disabled:opacity-50"
              >
                Save
              </button>
              <StatusPill tone={org.status === "active" ? "success" : "muted"}>
                {org.status}
              </StatusPill>
              <span className="text-xs text-text-muted">
                {org.id} · {org.tenant_count ?? tenants.length} workspace(s)
              </span>
            </form>
          </section>

          <section className="rounded-3xl border border-black/5 bg-white/80 p-5 shadow-sm">
            <h2 className="mb-3 text-sm font-bold uppercase tracking-[0.14em] text-text-soft">
              Workspaces you belong to
            </h2>
            <ul className="space-y-2">
              {tenants.map((t) => (
                <li
                  key={t.id}
                  className="flex items-center justify-between rounded-2xl border border-black/5 px-3 py-2 text-sm"
                >
                  <span className="font-semibold">
                    {t.name}{" "}
                    <span className="text-xs text-text-muted">({t.id})</span>
                  </span>
                  <span className="flex gap-2">
                    {t.current ? <StatusPill tone="info">current</StatusPill> : null}
                    <StatusPill tone={t.status === "active" ? "success" : "muted"}>
                      {t.status}
                    </StatusPill>
                  </span>
                </li>
              ))}
            </ul>
          </section>

          <section className="rounded-3xl border border-black/5 bg-white/80 p-5 shadow-sm">
            <h2 className="mb-3 text-sm font-bold uppercase tracking-[0.14em] text-text-soft">
              Add team member
            </h2>
            <form onSubmit={onAddMember} className="flex flex-wrap gap-2">
              <input
                className="h-10 min-w-[220px] flex-1 rounded-xl border border-black/10 bg-white px-3 text-sm"
                placeholder="email@company.com"
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
              />
              <select
                className="h-10 rounded-xl border border-black/10 bg-white px-3 text-sm"
                value={role}
                onChange={(e) => setRole(e.target.value)}
              >
                <option value="member">member</option>
                <option value="admin">admin</option>
                <option value="owner">owner</option>
              </select>
              <input
                className="h-10 min-w-[180px] flex-1 rounded-xl border border-black/10 bg-white px-3 text-sm"
                placeholder="Password (new users; blank = temporary)"
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
              />
              <button
                type="submit"
                disabled={busy || !email.trim()}
                className="rounded-full bg-primary px-4 py-2 text-sm font-normal text-white disabled:opacity-50"
              >
                Add member
              </button>
            </form>
            {members.length > 0 ? (
              <ul className="mt-4 space-y-1 text-sm">
                {members.map((m) => (
                  <li
                    key={m.user_id}
                    className="flex items-center justify-between rounded-xl border border-black/5 px-3 py-1.5"
                  >
                    <span>{m.email}</span>
                    <StatusPill tone="muted">{m.membership_role}</StatusPill>
                  </li>
                ))}
              </ul>
            ) : null}
          </section>
        </>
      ) : null}
    </div>
  );
}
