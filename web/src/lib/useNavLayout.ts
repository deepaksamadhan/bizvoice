"use client";

import { useCallback, useEffect, useState } from "react";
import {
  DEFAULT_NAV_LAYOUT,
  NAV_LAYOUT_KEY,
  createGroup,
  deleteGroup,
  moveItemToGroup,
  pinItem,
  readNavLayout,
  renameGroup,
  reorderGroupItems,
  reorderGroups,
  reorderPinned,
  toggleGroupCollapsed,
  unpinItem,
  writeNavLayout,
  type NavLayout,
} from "@/lib/navLayout";
import type { NavItemId } from "@/lib/nav";

export function useNavLayout() {
  const [layout, setLayout] = useState<NavLayout>(DEFAULT_NAV_LAYOUT);
  const [hydrated, setHydrated] = useState(false);

  useEffect(() => {
    setLayout(readNavLayout());
    setHydrated(true);
  }, []);

  const commit = useCallback((next: NavLayout) => {
    setLayout(next);
    writeNavLayout(next);
  }, []);

  const unpin = useCallback(
    (itemId: NavItemId) => commit(unpinItem(layout, itemId)),
    [commit, layout],
  );

  const pinToTop = useCallback(
    (itemId: NavItemId) =>
      commit(pinItem(layout, itemId, { type: "pinned" })),
    [commit, layout],
  );

  const moveTo = useCallback(
    (itemId: NavItemId, groupId: string | null) =>
      commit(moveItemToGroup(layout, itemId, groupId)),
    [commit, layout],
  );

  const addGroup = useCallback(
    (name: string, moveItemId?: NavItemId) =>
      commit(createGroup(layout, name, { moveItemId })),
    [commit, layout],
  );

  const rename = useCallback(
    (groupId: string, name: string) =>
      commit(renameGroup(layout, groupId, name)),
    [commit, layout],
  );

  const removeGroup = useCallback(
    (groupId: string) => commit(deleteGroup(layout, groupId)),
    [commit, layout],
  );

  const toggleCollapsed = useCallback(
    (groupId: string) => commit(toggleGroupCollapsed(layout, groupId)),
    [commit, layout],
  );

  const reorderPin = useCallback(
    (from: number, to: number) => commit(reorderPinned(layout, from, to)),
    [commit, layout],
  );

  const reorderInGroup = useCallback(
    (groupId: string, from: number, to: number) =>
      commit(reorderGroupItems(layout, groupId, from, to)),
    [commit, layout],
  );

  const reorderGroupList = useCallback(
    (from: number, to: number) => commit(reorderGroups(layout, from, to)),
    [commit, layout],
  );

  const reset = useCallback(() => {
    localStorage.removeItem(NAV_LAYOUT_KEY);
    commit(structuredClone(DEFAULT_NAV_LAYOUT));
  }, [commit]);

  return {
    layout,
    hydrated,
    unpin,
    pinToTop,
    moveTo,
    addGroup,
    rename,
    removeGroup,
    toggleCollapsed,
    reorderPin,
    reorderInGroup,
    reorderGroupList,
    reset,
  };
}
