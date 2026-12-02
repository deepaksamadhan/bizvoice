/**
 * HubSpot Personalized Navigation layout model.
 *
 * Matches production behaviors from HubSpot Personalized Navigation (beta):
 * - Always-visible expanded sidebar with icon + label
 * - Top-level pinned items (ungrouped)
 * - User-named collapsible groups
 * - Pin / unpin, Move to…, Create new group, Rename group, Drag reorder
 *
 * Catalog of tools lives in nav.ts; this file only stores layout composition.
 */

import {
  findSecondaryItem,
  type NavItemId,
  type NavSecondaryItem,
} from "@/lib/nav";

export const NAV_LAYOUT_KEY = "bizvoice.nav.personalizedLayout.v1";

export type NavGroupLayout = {
  id: string;
  name: string;
  collapsed: boolean;
  items: NavItemId[];
};

export type NavLayout = {
  version: 1;
  /** Ungrouped pinned tools under Home (order = display order). */
  pinned: NavItemId[];
  /** Named collapsible sections. */
  groups: NavGroupLayout[];
};

/** Default layout mirrors the HubSpot Personalized Navigation screenshot. */
export const DEFAULT_NAV_LAYOUT: NavLayout = {
  version: 1,
  pinned: [
    "crm.contacts",
    "crm.companies",
    "crm.deals",
    "crm.tasks",
    "brz.agent-hub",
    "brz.automation-overview",
    "brz.marketing-studio",
  ],
  groups: [
    {
      id: "grp.sales",
      name: "Sales",
      collapsed: false,
      items: ["sales.activity", "sales.workspace"],
    },
    {
      id: "grp.platform",
      name: "Platform",
      collapsed: false,
      items: [
        "data.integration",
        "more.conversations",
        "more.tools",
        "dev.home",
        "more.calls",
        "more.numbers",
        "more.whatsapp",
        "crm.inbox",
        "crm.tickets",
        "svc.knowledge-base",
        "auto.workflows",
        "rpt.dashboards",
        "more.leads",
        "more.pipelines",
        "more.calendar",
        "more.business",
      ],
    },
  ],
};

function isStringArray(value: unknown): value is string[] {
  return Array.isArray(value) && value.every((x) => typeof x === "string");
}

function sanitizeLayout(raw: unknown): NavLayout | null {
  if (!raw || typeof raw !== "object") return null;
  const obj = raw as Record<string, unknown>;
  if (obj.version !== 1) return null;
  if (!isStringArray(obj.pinned)) return null;
  if (!Array.isArray(obj.groups)) return null;

  const groups: NavGroupLayout[] = [];
  for (const g of obj.groups) {
    if (!g || typeof g !== "object") continue;
    const group = g as Record<string, unknown>;
    if (typeof group.id !== "string" || typeof group.name !== "string") continue;
    if (!isStringArray(group.items)) continue;
    groups.push({
      id: group.id,
      name: group.name.trim() || "Untitled",
      collapsed: Boolean(group.collapsed),
      items: group.items.filter((id) => Boolean(findSecondaryItem(id))),
    });
  }

  const seen = new Set<string>();
  const pinned: NavItemId[] = [];
  for (const id of obj.pinned) {
    if (!findSecondaryItem(id) || seen.has(id)) continue;
    seen.add(id);
    pinned.push(id);
  }
  for (const group of groups) {
    group.items = group.items.filter((id) => {
      if (seen.has(id)) return false;
      seen.add(id);
      return true;
    });
  }

  return { version: 1, pinned, groups };
}

export function readNavLayout(): NavLayout {
  if (typeof window === "undefined") {
    return structuredClone(DEFAULT_NAV_LAYOUT);
  }
  try {
    const raw = localStorage.getItem(NAV_LAYOUT_KEY);
    if (!raw) return structuredClone(DEFAULT_NAV_LAYOUT);
    const parsed = sanitizeLayout(JSON.parse(raw) as unknown);
    return parsed ?? structuredClone(DEFAULT_NAV_LAYOUT);
  } catch {
    return structuredClone(DEFAULT_NAV_LAYOUT);
  }
}

export function writeNavLayout(layout: NavLayout) {
  localStorage.setItem(NAV_LAYOUT_KEY, JSON.stringify(layout));
}

export function resolveItems(ids: NavItemId[]): NavSecondaryItem[] {
  return ids
    .map((id) => findSecondaryItem(id))
    .filter((item): item is NavSecondaryItem => Boolean(item));
}

export function allPlacedIds(layout: NavLayout): Set<NavItemId> {
  const set = new Set<NavItemId>(layout.pinned);
  for (const g of layout.groups) {
    for (const id of g.items) set.add(id);
  }
  return set;
}

export function unpinItem(layout: NavLayout, itemId: NavItemId): NavLayout {
  return {
    ...layout,
    pinned: layout.pinned.filter((id) => id !== itemId),
    groups: layout.groups.map((g) => ({
      ...g,
      items: g.items.filter((id) => id !== itemId),
    })),
  };
}

export function pinItem(
  layout: NavLayout,
  itemId: NavItemId,
  target: { type: "pinned" } | { type: "group"; groupId: string },
  index?: number,
): NavLayout {
  if (!findSecondaryItem(itemId)) return layout;
  let next = unpinItem(layout, itemId);

  if (target.type === "pinned") {
    const pinned = [...next.pinned];
    const at = index ?? pinned.length;
    pinned.splice(at, 0, itemId);
    return { ...next, pinned };
  }

  return {
    ...next,
    groups: next.groups.map((g) => {
      if (g.id !== target.groupId) return g;
      const items = [...g.items];
      const at = index ?? items.length;
      items.splice(at, 0, itemId);
      return { ...g, items };
    }),
  };
}

export function moveItemToGroup(
  layout: NavLayout,
  itemId: NavItemId,
  groupId: string | null,
): NavLayout {
  if (groupId === null) {
    return pinItem(layout, itemId, { type: "pinned" });
  }
  return pinItem(layout, itemId, { type: "group", groupId });
}

export function createGroup(
  layout: NavLayout,
  name: string,
  opts?: { moveItemId?: NavItemId },
): NavLayout {
  const id = `grp.${Date.now().toString(36)}`;
  const group: NavGroupLayout = {
    id,
    name: name.trim() || "New group",
    collapsed: false,
    items: [],
  };
  let next: NavLayout = {
    ...layout,
    groups: [...layout.groups, group],
  };
  if (opts?.moveItemId) {
    next = moveItemToGroup(next, opts.moveItemId, id);
  }
  return next;
}

export function renameGroup(
  layout: NavLayout,
  groupId: string,
  name: string,
): NavLayout {
  const trimmed = name.trim();
  if (!trimmed) return layout;
  return {
    ...layout,
    groups: layout.groups.map((g) =>
      g.id === groupId ? { ...g, name: trimmed } : g,
    ),
  };
}

export function deleteGroup(layout: NavLayout, groupId: string): NavLayout {
  const group = layout.groups.find((g) => g.id === groupId);
  if (!group) return layout;
  return {
    ...layout,
    pinned: [...layout.pinned, ...group.items],
    groups: layout.groups.filter((g) => g.id !== groupId),
  };
}

export function toggleGroupCollapsed(
  layout: NavLayout,
  groupId: string,
): NavLayout {
  return {
    ...layout,
    groups: layout.groups.map((g) =>
      g.id === groupId ? { ...g, collapsed: !g.collapsed } : g,
    ),
  };
}

export function reorderPinned(
  layout: NavLayout,
  fromIndex: number,
  toIndex: number,
): NavLayout {
  if (fromIndex === toIndex) return layout;
  const pinned = [...layout.pinned];
  if (
    fromIndex < 0 ||
    toIndex < 0 ||
    fromIndex >= pinned.length ||
    toIndex >= pinned.length
  ) {
    return layout;
  }
  const [moved] = pinned.splice(fromIndex, 1);
  pinned.splice(toIndex, 0, moved);
  return { ...layout, pinned };
}

export function reorderGroupItems(
  layout: NavLayout,
  groupId: string,
  fromIndex: number,
  toIndex: number,
): NavLayout {
  if (fromIndex === toIndex) return layout;
  return {
    ...layout,
    groups: layout.groups.map((g) => {
      if (g.id !== groupId) return g;
      const items = [...g.items];
      if (
        fromIndex < 0 ||
        toIndex < 0 ||
        fromIndex >= items.length ||
        toIndex >= items.length
      ) {
        return g;
      }
      const [moved] = items.splice(fromIndex, 1);
      items.splice(toIndex, 0, moved);
      return { ...g, items };
    }),
  };
}

export function reorderGroups(
  layout: NavLayout,
  fromIndex: number,
  toIndex: number,
): NavLayout {
  if (fromIndex === toIndex) return layout;
  const groups = [...layout.groups];
  if (
    fromIndex < 0 ||
    toIndex < 0 ||
    fromIndex >= groups.length ||
    toIndex >= groups.length
  ) {
    return layout;
  }
  const [moved] = groups.splice(fromIndex, 1);
  groups.splice(toIndex, 0, moved);
  return { ...layout, groups };
}
