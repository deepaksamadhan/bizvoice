"use client";

import Link from "next/link";
import { FormEvent, useCallback, useEffect, useMemo, useState } from "react";
import { PageHeader } from "@/components/PageHeader";
import { StatusPill } from "@/components/StatusPill";
import { ApiError } from "@/lib/api/client";
import {
  createRole,
  listMembers,
  listPermissions,
  listRoles,
  setMemberRoles,
  setRolePermissions,
  type MemberItem,
  type PermissionItem,
  type RoleItem,
} from "@/lib/api/rbac";
import { useAuth } from "@/lib/auth/AuthProvider";

function errMessage(err: unknown, fallback: string): string {
  if (err instanceof ApiError) return err.message || fallback;
  if (err instanceof Error && err.message) return err.message;
  return fallback;
}

function isForbidden(err: unknown): boolean {
  return err instanceof ApiError && err.status === 403;
}

export default function AccessSettingsPage() {
  const { ready, tenantId, tenants } = useAuth();
  const tenantLabel =
    tenants.find((t) => t.id === tenantId)?.name ?? tenantId ?? "—";

  const [permissions, setPermissions] = useState<PermissionItem[]>([]);
  const [roles, setRoles] = useState<RoleItem[]>([]);
  const [members, setMembers] = useState<MemberItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [canReadRoles, setCanReadRoles] = useState(true);
  const [canReadMembers, setCanReadMembers] = useState(true);
  const [canWriteRoles, setCanWriteRoles] = useState(true);
  const [canWriteMembers, setCanWriteMembers] = useState(true);

  const [toast, setToast] = useState<{
    tone: "ok" | "err";
    text: string;
  } | null>(null);

  const [newRoleName, setNewRoleName] = useState("");
  const [creatingRole, setCreatingRole] = useState(false);
  const [selectedRoleId, setSelectedRoleId] = useState<string | null>(null);
  const [draftCodes, setDraftCodes] = useState<string[]>([]);
  const [savingPerms, setSavingPerms] = useState(false);

  const [memberDrafts, setMemberDrafts] = useState<Record<string, string[]>>(
    {},
  );
  const [savingMemberId, setSavingMemberId] = useState<string | null>(null);

  const selectedRole = useMemo(
    () => roles.find((r) => r.id === selectedRoleId) ?? null,
    [roles, selectedRoleId],
  );

  const showToast = useCallback((tone: "ok" | "err", text: string) => {
    setToast({ tone, text });
  }, []);

  const load = useCallback(
    async (id: string) => {
      setLoading(true);
      setLoadError(null);
      setToast(null);

      const [rolesRes, permsRes, membersRes] = await Promise.allSettled([
        listRoles(id),
        listPermissions(id),
        listMembers(id),
      ]);

      let nextRoles: RoleItem[] = [];
      let rolesOk = false;
      if (rolesRes.status === "fulfilled") {
        nextRoles = rolesRes.value.items ?? [];
        setRoles(nextRoles);
        setCanReadRoles(true);
        rolesOk = true;
      } else if (isForbidden(rolesRes.reason)) {
        setRoles([]);
        setCanReadRoles(false);
        setCanWriteRoles(false);
      } else {
        setLoadError(errMessage(rolesRes.reason, "Failed to load roles"));
        setLoading(false);
        return;
      }

      if (permsRes.status === "fulfilled") {
        setPermissions(permsRes.value.items ?? []);
      } else if (isForbidden(permsRes.reason)) {
        setPermissions([]);
      } else if (rolesOk) {
        // permissions require same gate as roles; soft-fail
        setPermissions([]);
      }

      if (membersRes.status === "fulfilled") {
        const items = membersRes.value.items ?? [];
        setMembers(items);
        setCanReadMembers(true);
        const drafts: Record<string, string[]> = {};
        for (const m of items) {
          drafts[m.user_id] = m.roles.map((r) => r.id);
        }
        setMemberDrafts(drafts);
      } else if (isForbidden(membersRes.reason)) {
        setMembers([]);
        setCanReadMembers(false);
        setCanWriteMembers(false);
        setMemberDrafts({});
      } else {
        setLoadError(errMessage(membersRes.reason, "Failed to load members"));
        setLoading(false);
        return;
      }

      setSelectedRoleId((prev) => {
        if (prev && nextRoles.some((r) => r.id === prev)) return prev;
        return nextRoles[0]?.id ?? null;
      });
      setLoading(false);
    },
    [],
  );

  useEffect(() => {
    if (!ready) return;
    if (!tenantId) {
      setLoading(false);
      setLoadError("Select a tenant to manage access.");
      setRoles([]);
      setMembers([]);
      return;
    }
    void load(tenantId);
  }, [ready, tenantId, load]);

  useEffect(() => {
    if (!selectedRole) {
      setDraftCodes([]);
      return;
    }
    setDraftCodes([...(selectedRole.permission_codes ?? [])]);
  }, [selectedRole]);

  async function onCreateRole(e: FormEvent) {
    e.preventDefault();
    if (!tenantId || !newRoleName.trim() || !canWriteRoles) return;
    setCreatingRole(true);
    try {
      const created = await createRole(tenantId, newRoleName.trim());
      setNewRoleName("");
      showToast("ok", `Role “${created.name}” created`);
      await load(tenantId);
      setSelectedRoleId(created.id);
    } catch (err) {
      if (isForbidden(err)) {
        setCanWriteRoles(false);
        showToast("err", "You do not have permission to manage roles");
      } else {
        showToast("err", errMessage(err, "Could not create role"));
      }
    } finally {
      setCreatingRole(false);
    }
  }

  function toggleCode(code: string) {
    if (selectedRole?.is_system || !canWriteRoles) return;
    setDraftCodes((prev) =>
      prev.includes(code) ? prev.filter((c) => c !== code) : [...prev, code],
    );
  }

  async function onSavePermissions() {
    if (!tenantId || !selectedRole || selectedRole.is_system || !canWriteRoles) {
      return;
    }
    setSavingPerms(true);
    try {
      const updated = await setRolePermissions(
        tenantId,
        selectedRole.id,
        draftCodes,
      );
      setRoles((prev) =>
        prev.map((r) =>
          r.id === updated.id
            ? { ...r, permission_codes: updated.permission_codes ?? [] }
            : r,
        ),
      );
      showToast("ok", "Permissions saved");
    } catch (err) {
      if (isForbidden(err)) {
        setCanWriteRoles(false);
        showToast("err", "You do not have permission to manage roles");
      } else {
        showToast("err", errMessage(err, "Could not save permissions"));
      }
    } finally {
      setSavingPerms(false);
    }
  }

  function toggleMemberRole(userId: string, roleId: string) {
    if (!canWriteMembers) return;
    setMemberDrafts((prev) => {
      const current = prev[userId] ?? [];
      const next = current.includes(roleId)
        ? current.filter((id) => id !== roleId)
        : [...current, roleId];
      return { ...prev, [userId]: next };
    });
  }

  async function onSaveMemberRoles(userId: string) {
    if (!tenantId || !canWriteMembers) return;
    const roleIds = memberDrafts[userId] ?? [];
    if (roleIds.length < 1) {
      showToast("err", "Select at least one role");
      return;
    }
    setSavingMemberId(userId);
    try {
      await setMemberRoles(tenantId, userId, roleIds);
      showToast("ok", "Member roles updated");
      await load(tenantId);
    } catch (err) {
      if (isForbidden(err)) {
        setCanWriteMembers(false);
        showToast("err", "You do not have permission to assign roles");
      } else {
        showToast("err", errMessage(err, "Could not update member roles"));
      }
    } finally {
      setSavingMemberId(null);
    }
  }

  return (
    <div>
      <PageHeader
        title="Access"
        description={`Members and roles for ${tenantLabel}.`}
        actions={
          <Link
            href="/app/settings"
            className="inline-flex h-10 items-center rounded-2xl border border-line bg-white px-4 text-sm font-bold text-text"
          >
            ← Settings
          </Link>
        }
      />

      {toast ? (
        <p
          className={`mb-4 rounded-2xl px-4 py-3 text-sm font-medium ${
            toast.tone === "ok"
              ? "bg-emerald-50 text-emerald-700"
              : "bg-rose-50 text-rose-700"
          }`}
        >
          {toast.text}
        </p>
      ) : null}

      {!ready || loading ? (
        <p className="text-sm text-text-muted">Loading access…</p>
      ) : loadError ? (
        <p className="rounded-2xl bg-rose-50 px-4 py-3 text-sm font-medium text-rose-700">
          {loadError}
        </p>
      ) : (
        <div className="grid gap-4 xl:grid-cols-2">
          <section className="card space-y-4 p-6">
            <div className="flex items-center justify-between gap-3">
              <h2 className="text-lg font-bold">Roles</h2>
              <StatusPill tone={canReadRoles ? "info" : "warn"}>
                {canReadRoles ? `${roles.length} roles` : "No access"}
              </StatusPill>
            </div>

            {!canReadRoles ? (
              <p className="text-sm text-text-muted">
                You need <code className="font-mono text-xs">roles.read</code> to
                view roles.
              </p>
            ) : (
              <>
                {canWriteRoles ? (
                  <form
                    onSubmit={onCreateRole}
                    className="flex flex-col gap-2 sm:flex-row sm:items-end"
                  >
                    <label className="block flex-1 text-sm font-semibold text-text">
                      Custom role name
                      <input
                        value={newRoleName}
                        onChange={(e) => setNewRoleName(e.target.value)}
                        placeholder="e.g. support"
                        required
                        className="mt-1.5 h-11 w-full rounded-2xl border border-line bg-white px-3 text-sm outline-none focus:border-sky-300 focus:shadow-[0_0_0_4px_rgba(56,189,248,0.15)]"
                      />
                    </label>
                    <button
                      type="submit"
                      disabled={creatingRole || !newRoleName.trim()}
                      className="h-11 shrink-0 rounded-2xl border border-line bg-white px-4 text-sm font-bold disabled:opacity-60"
                    >
                      {creatingRole ? "Creating…" : "Create role"}
                    </button>
                  </form>
                ) : (
                  <p className="text-xs text-text-soft">
                    Role edits require{" "}
                    <code className="font-mono">roles.write</code>.
                  </p>
                )}

                <div className="flex flex-wrap gap-2">
                  {roles.map((role) => {
                    const active = role.id === selectedRoleId;
                    return (
                      <button
                        key={role.id}
                        type="button"
                        onClick={() => setSelectedRoleId(role.id)}
                        className={`rounded-full border px-3 py-1.5 text-xs font-bold transition ${
                          active
                            ? "border-sky-300 bg-sky-50 text-sky-800"
                            : "border-line bg-white text-text-muted"
                        }`}
                      >
                        {role.name}
                        {role.is_system ? " · system" : ""}
                      </button>
                    );
                  })}
                </div>

                {selectedRole ? (
                  <div className="space-y-3 rounded-2xl border border-line bg-bg-muted/40 p-4">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <div className="text-sm font-bold">{selectedRole.name}</div>
                        <div className="text-xs text-text-soft">
                          {selectedRole.is_system
                            ? "System role permissions are read-only"
                            : "Toggle permissions, then save"}
                        </div>
                      </div>
                      {selectedRole.is_system ? (
                        <StatusPill tone="muted">System</StatusPill>
                      ) : null}
                    </div>

                    <ul className="max-h-72 space-y-2 overflow-y-auto">
                      {permissions.map((perm) => {
                        const checked = draftCodes.includes(perm.code);
                        const locked =
                          selectedRole.is_system || !canWriteRoles;
                        return (
                          <li key={perm.code}>
                            <label
                              className={`flex cursor-pointer items-start gap-3 rounded-xl border border-transparent px-2 py-1.5 text-sm ${
                                locked ? "cursor-default opacity-80" : "hover:bg-white"
                              }`}
                            >
                              <input
                                type="checkbox"
                                className="mt-1 h-4 w-4 accent-sky-600"
                                checked={checked}
                                disabled={locked}
                                onChange={() => toggleCode(perm.code)}
                              />
                              <span>
                                <span className="block font-mono text-xs font-semibold">
                                  {perm.code}
                                </span>
                                <span className="block text-xs text-text-muted">
                                  {perm.description}
                                </span>
                              </span>
                            </label>
                          </li>
                        );
                      })}
                    </ul>

                    {!selectedRole.is_system && canWriteRoles ? (
                      <button
                        type="button"
                        disabled={savingPerms}
                        onClick={() => void onSavePermissions()}
                        className="h-10 rounded-full bg-primary px-4 text-sm font-bold text-white disabled:opacity-60"
                      >
                        {savingPerms ? "Saving…" : "Save permissions"}
                      </button>
                    ) : null}
                  </div>
                ) : null}
              </>
            )}
          </section>

          <section className="card space-y-4 p-6">
            <div className="flex items-center justify-between gap-3">
              <h2 className="text-lg font-bold">Members</h2>
              <StatusPill tone={canReadMembers ? "info" : "warn"}>
                {canReadMembers ? `${members.length} members` : "No access"}
              </StatusPill>
            </div>

            {!canReadMembers ? (
              <p className="text-sm text-text-muted">
                You need <code className="font-mono text-xs">members.read</code>{" "}
                to view members.
              </p>
            ) : members.length === 0 ? (
              <p className="text-sm text-text-muted">No members found.</p>
            ) : (
              <ul className="divide-y divide-line">
                {members.map((member) => {
                  const draft = memberDrafts[member.user_id] ?? [];
                  return (
                    <li key={member.user_id} className="space-y-3 py-4 first:pt-0 last:pb-0">
                      <div className="flex flex-wrap items-start justify-between gap-2">
                        <div className="min-w-0">
                          <div className="truncate text-sm font-bold">
                            {member.full_name || member.email}
                          </div>
                          <div className="truncate text-xs text-text-muted">
                            {member.email}
                          </div>
                          <div className="mt-1 text-[11px] text-text-soft">
                            Legacy membership: {member.membership_role} ·{" "}
                            {member.status}
                          </div>
                        </div>
                      </div>

                      <div className="flex flex-wrap gap-2">
                        {roles.map((role) => {
                          const checked = draft.includes(role.id);
                          return (
                            <label
                              key={role.id}
                              className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs font-semibold ${
                                checked
                                  ? "border-indigo-200 bg-indigo-50 text-indigo-800"
                                  : "border-line bg-white text-text-muted"
                              } ${!canWriteMembers ? "opacity-70" : ""}`}
                            >
                              <input
                                type="checkbox"
                                className="h-3.5 w-3.5 accent-indigo-600"
                                checked={checked}
                                disabled={!canWriteMembers}
                                onChange={() =>
                                  toggleMemberRole(member.user_id, role.id)
                                }
                              />
                              {role.name}
                            </label>
                          );
                        })}
                      </div>

                      {canWriteMembers ? (
                        <button
                          type="button"
                          disabled={savingMemberId === member.user_id}
                          onClick={() => void onSaveMemberRoles(member.user_id)}
                          className="h-9 rounded-xl border border-line bg-white px-3 text-xs font-bold disabled:opacity-60"
                        >
                          {savingMemberId === member.user_id
                            ? "Saving…"
                            : "Save roles"}
                        </button>
                      ) : null}
                    </li>
                  );
                })}
              </ul>
            )}

            {canReadMembers && !canWriteMembers ? (
              <p className="text-xs text-text-soft">
                Assigning roles requires{" "}
                <code className="font-mono">members.write</code>.
              </p>
            ) : null}
          </section>
        </div>
      )}
    </div>
  );
}
