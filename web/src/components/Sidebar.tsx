"use client";

import {
  useEffect,
  useMemo,
  useRef,
  useState,
  type DragEvent,
  type ReactNode,
} from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  ChevronDown,
  ChevronRight,
  ChevronUp,
  GripVertical,
  Home,
  MoreHorizontal,
  Pencil,
  PinOff,
  Plus,
  Trash2,
} from "lucide-react";
import { BrandMark } from "@/components/BrandMark";
import { getAllSecondaryItems, isNavItemActive, type NavItemId } from "@/lib/nav";
import {
  allPlacedIds,
  resolveItems,
  type NavGroupLayout,
} from "@/lib/navLayout";
import { useNavLayout } from "@/lib/useNavLayout";

type MenuState =
  | {
      kind: "item";
      itemId: NavItemId;
      x: number;
      y: number;
      showMoveTo: boolean;
    }
  | {
      kind: "group";
      groupId: string;
      x: number;
      y: number;
    }
  | null;

function setItemMenuMoveTo(
  setMenu: (value: MenuState | ((prev: MenuState) => MenuState)) => void,
  show: boolean,
) {
  setMenu((prev) =>
    prev?.kind === "item" ? { ...prev, showMoveTo: show } : prev,
  );
}

type DragPayload =
  | { scope: "pinned"; index: number }
  | { scope: "group"; groupId: string; index: number }
  | { scope: "groups"; index: number };

function ItemRow({
  itemId,
  index,
  pathname,
  dragScope,
  groupId,
  onOpenMenu,
  onDragStart,
  onDragOver,
  onDragEnd,
}: {
  itemId: NavItemId;
  index: number;
  pathname: string;
  dragScope: "pinned" | "group";
  groupId?: string;
  onOpenMenu: (itemId: NavItemId, anchor: DOMRect) => void;
  onDragStart: (payload: DragPayload) => void;
  onDragOver: (e: DragEvent, payload: DragPayload) => void;
  onDragEnd: () => void;
}) {
  const item = resolveItems([itemId])[0];
  if (!item) return null;

  const active = isNavItemActive(pathname, item);
  const comingSoon = !item.href;
  const Icon = item.icon ?? MoreHorizontal;
  const menuBtnRef = useRef<HTMLButtonElement>(null);

  const body = (
    <>
      <span
        className="flex w-4 shrink-0 cursor-grab items-center justify-center text-white/0 transition group-hover:text-white/45 active:cursor-grabbing"
        draggable
        onDragStart={(e) => {
          e.stopPropagation();
          onDragStart(
            dragScope === "pinned"
              ? { scope: "pinned", index }
              : { scope: "group", groupId: groupId!, index },
          );
        }}
        onDragEnd={onDragEnd}
        aria-hidden
      >
        <GripVertical size={12} />
      </span>
      <Icon
        size={16}
        strokeWidth={1.75}
        className={
          comingSoon
            ? "shrink-0 text-white/35"
            : active
              ? "shrink-0 text-white"
              : "shrink-0 text-white/55"
        }
      />
      <span className="min-w-0 flex-1 truncate">{item.label}</span>
      {item.badge ? (
        <span className="shrink-0 rounded-[4px] bg-white/10 px-1.5 py-0.5 text-[10px] text-white/65">
          {item.badge}
        </span>
      ) : null}
      {comingSoon ? (
        <span className="shrink-0 text-[10px] text-white/35">Soon</span>
      ) : null}
    </>
  );

  return (
    <li
      className="group relative"
      onDragOver={(e) =>
        onDragOver(
          e,
          dragScope === "pinned"
            ? { scope: "pinned", index }
            : { scope: "group", groupId: groupId!, index },
        )
      }
    >
      {comingSoon ? (
        <div
          className={`flex w-full items-center gap-2 rounded-[8px] py-1.5 pr-8 pl-1 text-[13px] text-white/45 ${
            active ? "bg-white/12" : ""
          }`}
        >
          {body}
        </div>
      ) : (
        <Link
          href={item.href!}
          className={`flex w-full items-center gap-2 rounded-[8px] py-1.5 pr-8 pl-1 text-[13px] transition ${
            active
              ? "bg-white/12 font-semibold text-white"
              : "font-normal text-white/85 hover:bg-white/8 hover:text-white"
          }`}
        >
          {body}
        </Link>
      )}

      <button
        ref={menuBtnRef}
        type="button"
        title="More options"
        aria-label={`Options for ${item.label}`}
        className="absolute top-1/2 right-1 flex h-6 w-6 -translate-y-1/2 items-center justify-center rounded-[6px] text-white/0 transition group-hover:text-white/70 hover:bg-white/10 hover:text-white"
        onClick={(e) => {
          e.preventDefault();
          e.stopPropagation();
          const rect =
            menuBtnRef.current?.getBoundingClientRect() ??
            (e.currentTarget as HTMLButtonElement).getBoundingClientRect();
          onOpenMenu(itemId, rect);
        }}
      >
        <MoreHorizontal size={14} />
      </button>
    </li>
  );
}

function ContextMenus({
  menu,
  setMenu,
  groups,
  onClose,
  onUnpin,
  onMoveTo,
  onCreateGroup,
  onRenameGroup,
  onDeleteGroup,
}: {
  menu: MenuState;
  setMenu: (value: MenuState | ((prev: MenuState) => MenuState)) => void;
  groups: NavGroupLayout[];
  onClose: () => void;
  onUnpin: (id: NavItemId) => void;
  onMoveTo: (id: NavItemId, groupId: string | null) => void;
  onCreateGroup: (itemId: NavItemId) => void;
  onRenameGroup: (groupId: string) => void;
  onDeleteGroup: (groupId: string) => void;
}) {
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!menu) return;
    const onDoc = (e: MouseEvent) => {
      if (!ref.current?.contains(e.target as Node)) onClose();
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    document.addEventListener("mousedown", onDoc);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onDoc);
      document.removeEventListener("keydown", onKey);
    };
  }, [menu, onClose]);

  if (!menu) return null;

  const style = {
    top: Math.min(menu.y, window.innerHeight - 220),
    left: Math.min(menu.x, window.innerWidth - 260),
  } as const;

  if (menu.kind === "group") {
    return (
      <div
        ref={ref}
        style={style}
        className="fixed z-[80] min-w-[200px] overflow-hidden rounded-[8px] border border-white/10 bg-[#2d2d2d] py-1 text-sm text-white shadow-[var(--shadow-lg)]"
      >
        <button
          type="button"
          className="flex w-full items-center gap-2 px-3 py-2 text-left hover:bg-white/10"
          onClick={() => {
            onRenameGroup(menu.groupId);
            onClose();
          }}
        >
          <Pencil size={14} className="text-white/55" />
          Rename group
        </button>
        <button
          type="button"
          className="flex w-full items-center gap-2 px-3 py-2 text-left hover:bg-white/10"
          onClick={() => {
            onDeleteGroup(menu.groupId);
            onClose();
          }}
        >
          <Trash2 size={14} className="text-white/55" />
          Delete group
        </button>
      </div>
    );
  }

  return (
    <div
      ref={ref}
      style={style}
      className="fixed z-[80] min-w-[220px] overflow-visible rounded-[8px] border border-white/10 bg-[#2d2d2d] py-1 text-sm text-white shadow-[var(--shadow-lg)]"
    >
      <div
        className="relative"
        onMouseEnter={() => setItemMenuMoveTo(setMenu, true)}
        onMouseLeave={() => setItemMenuMoveTo(setMenu, false)}
      >
        <button
          type="button"
          className="flex w-full items-center justify-between gap-3 px-3 py-2 text-left hover:bg-white/10"
          onClick={(e) => {
            e.stopPropagation();
            setItemMenuMoveTo(setMenu, true);
          }}
        >
          <span>Move to...</span>
          <ChevronRight size={14} className="text-white/55" />
        </button>

        {menu.showMoveTo ? (
          <div className="absolute top-0 left-[calc(100%-4px)] min-w-[180px] rounded-[8px] border border-white/10 bg-[#2d2d2d] py-1 shadow-[var(--shadow-lg)]">
            <button
              type="button"
              className="flex w-full items-center px-3 py-2 text-left hover:bg-white/10"
              onClick={() => {
                onMoveTo(menu.itemId, null);
                onClose();
              }}
            >
              Top of navigation
            </button>
            {groups.map((g) => (
              <button
                key={g.id}
                type="button"
                className="flex w-full items-center px-3 py-2 text-left hover:bg-white/10"
                onClick={() => {
                  onMoveTo(menu.itemId, g.id);
                  onClose();
                }}
              >
                {g.name}
              </button>
            ))}
            <div className="my-1 border-t border-white/10" />
            <button
              type="button"
              className="flex w-full items-center gap-2 px-3 py-2 text-left hover:bg-white/10"
              onClick={() => {
                onCreateGroup(menu.itemId);
                onClose();
              }}
            >
              <Plus size={14} className="text-white/55" />
              Create new group
            </button>
          </div>
        ) : null}
      </div>

      <button
        type="button"
        className="flex w-full items-center gap-2 px-3 py-2 text-left hover:bg-white/10"
        onClick={() => {
          onUnpin(menu.itemId);
          onClose();
        }}
      >
        <PinOff size={14} className="text-white/55" />
        Unpin from navigation
      </button>
    </div>
  );
}

function PromptDialog({
  title,
  label,
  initial,
  confirmLabel,
  onCancel,
  onConfirm,
}: {
  title: string;
  label: string;
  initial: string;
  confirmLabel: string;
  onCancel: () => void;
  onConfirm: (value: string) => void;
}) {
  const [value, setValue] = useState(initial);
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    inputRef.current?.focus();
    inputRef.current?.select();
  }, []);

  return (
    <div className="fixed inset-0 z-[90] flex items-center justify-center bg-black/45 p-4">
      <div
        role="dialog"
        aria-modal="true"
        className="w-full max-w-sm border border-line bg-white shadow-[var(--shadow-lg)]"
        style={{ borderRadius: "var(--radius-md)" }}
      >
        <div className="border-b border-line px-4 py-3">
          <h2 className="text-sm font-semibold text-text">{title}</h2>
        </div>
        <form
          className="px-4 py-3"
          onSubmit={(e) => {
            e.preventDefault();
            if (!value.trim()) return;
            onConfirm(value.trim());
          }}
        >
          <label className="mb-1 block text-xs text-text-muted">{label}</label>
          <input
            ref={inputRef}
            value={value}
            onChange={(e) => setValue(e.target.value)}
            className="h-9 w-full rounded-[8px] border border-line bg-bg px-3 text-sm text-text outline-none focus:border-line-strong"
          />
          <div className="mt-4 flex justify-end gap-2">
            <button
              type="button"
              onClick={onCancel}
              className="rounded-full px-3 py-1.5 text-sm text-text-muted hover:bg-bg-muted"
            >
              Cancel
            </button>
            <button
              type="submit"
              className="rounded-full bg-text px-3 py-1.5 text-sm font-medium text-white hover:opacity-90"
            >
              {confirmLabel}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

export function Sidebar() {
  const pathname = usePathname();
  const {
    layout,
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
  } = useNavLayout();

  const [menu, setMenu] = useState<MenuState>(null);
  const [prompt, setPrompt] = useState<
    | { type: "create"; itemId: NavItemId }
    | { type: "rename"; groupId: string; name: string }
    | null
  >(null);
  const [catalogOpen, setCatalogOpen] = useState(false);
  const dragRef = useRef<DragPayload | null>(null);

  const placed = useMemo(() => allPlacedIds(layout), [layout]);
  const catalog = useMemo(
    () => getAllSecondaryItems().filter((item) => !placed.has(item.id)),
    [placed],
  );

  const homeActive = pathname === "/app";

  function openItemMenu(itemId: NavItemId, rect: DOMRect) {
    setMenu({
      kind: "item",
      itemId,
      x: rect.right + 6,
      y: rect.top,
      showMoveTo: true,
    });
  }

  function openGroupMenu(groupId: string, rect: DOMRect) {
    setMenu({ kind: "group", groupId, x: rect.right + 6, y: rect.top });
  }

  function onDragStart(payload: DragPayload) {
    dragRef.current = payload;
  }

  function onDragOver(e: DragEvent, target: DragPayload) {
    e.preventDefault();
    const from = dragRef.current;
    if (!from) return;
    if (from.scope !== target.scope) return;

    if (from.scope === "pinned" && target.scope === "pinned") {
      if (from.index === target.index) return;
      reorderPin(from.index, target.index);
      dragRef.current = { scope: "pinned", index: target.index };
      return;
    }

    if (from.scope === "group" && target.scope === "group") {
      if (from.groupId !== target.groupId) return;
      if (from.index === target.index) return;
      reorderInGroup(from.groupId, from.index, target.index);
      dragRef.current = {
        scope: "group",
        groupId: from.groupId,
        index: target.index,
      };
      return;
    }

    if (from.scope === "groups" && target.scope === "groups") {
      if (from.index === target.index) return;
      reorderGroupList(from.index, target.index);
      dragRef.current = { scope: "groups", index: target.index };
    }
  }

  function onDragEnd() {
    dragRef.current = null;
  }

  let section: ReactNode = null;
  section = (
    <>
      {layout.groups.map((group, groupIndex) => (
        <div
          key={group.id}
          className="mb-1"
          onDragOver={(e) =>
            onDragOver(e, { scope: "groups", index: groupIndex })
          }
        >
          <div className="group/header relative flex items-center">
            <button
              type="button"
              onClick={() => toggleCollapsed(group.id)}
              aria-expanded={!group.collapsed}
              className="flex min-w-0 flex-1 items-center gap-1.5 rounded-[8px] px-2 py-1.5 text-left text-[12px] font-semibold tracking-wide text-white/55 transition hover:bg-white/8 hover:text-white/80"
            >
              <span
                className="flex w-4 shrink-0 cursor-grab items-center justify-center text-white/0 transition group-hover/header:text-white/45 active:cursor-grabbing"
                draggable
                onDragStart={(e) => {
                  e.stopPropagation();
                  onDragStart({ scope: "groups", index: groupIndex });
                }}
                onDragEnd={onDragEnd}
                aria-hidden
              >
                <GripVertical size={12} />
              </span>
              <ChevronDown
                size={12}
                className={`shrink-0 transition ${
                  group.collapsed ? "-rotate-90" : "rotate-0"
                }`}
              />
              <span className="min-w-0 flex-1 truncate">{group.name}</span>
            </button>
            <button
              type="button"
              title="Group options"
              aria-label={`Options for ${group.name}`}
              className="mr-1 flex h-6 w-6 items-center justify-center rounded-[6px] text-white/0 transition group-hover/header:text-white/70 hover:bg-white/10 hover:text-white"
              onClick={(e) => {
                const rect = (
                  e.currentTarget as HTMLButtonElement
                ).getBoundingClientRect();
                openGroupMenu(group.id, rect);
              }}
            >
              <MoreHorizontal size={14} />
            </button>
          </div>

          {!group.collapsed ? (
            <ul className="m-0 flex list-none flex-col gap-0.5 p-0">
              {group.items.map((itemId, index) => (
                <ItemRow
                  key={itemId}
                  itemId={itemId}
                  index={index}
                  pathname={pathname}
                  dragScope="group"
                  groupId={group.id}
                  onOpenMenu={openItemMenu}
                  onDragStart={onDragStart}
                  onDragOver={onDragOver}
                  onDragEnd={onDragEnd}
                />
              ))}
            </ul>
          ) : null}
        </div>
      ))}
    </>
  );

  return (
    <aside className="relative z-20 flex h-screen w-[260px] shrink-0 flex-col bg-bg-sidebar text-text-on-dark">
      <div className="flex shrink-0 items-center gap-3 px-4 py-4">
        <BrandMark size="sm" onDark />
        <div>
          <div className="text-[15px] font-semibold tracking-tight text-white">
            BizVoice
          </div>
          <div className="text-[11px] font-normal text-white/55">AI Platform</div>
        </div>
      </div>

      <nav className="min-h-0 flex-1 overflow-y-auto overscroll-contain px-2 pb-3">
        <ul className="m-0 mb-2 flex list-none flex-col gap-0.5 p-0">
          <li>
            <Link
              href="/app"
              className={`flex w-full items-center gap-2 rounded-[8px] py-1.5 pr-2 pl-5 text-[13px] transition ${
                homeActive
                  ? "bg-white/12 font-semibold text-white"
                  : "font-normal text-white/85 hover:bg-white/8 hover:text-white"
              }`}
            >
              <Home
                size={16}
                strokeWidth={1.75}
                className={homeActive ? "text-white" : "text-white/55"}
              />
              <span>Home</span>
            </Link>
          </li>
        </ul>

        <ul className="m-0 mb-2 flex list-none flex-col gap-0.5 p-0">
          {layout.pinned.map((itemId, index) => (
            <ItemRow
              key={itemId}
              itemId={itemId}
              index={index}
              pathname={pathname}
              dragScope="pinned"
              onOpenMenu={openItemMenu}
              onDragStart={onDragStart}
              onDragOver={onDragOver}
              onDragEnd={onDragEnd}
            />
          ))}
        </ul>

        {section}

        <div className="mt-3 border-t border-white/10 pt-2">
          <button
            type="button"
            onClick={() => setCatalogOpen((v) => !v)}
            className="flex w-full items-center gap-2 rounded-[8px] px-3 py-1.5 text-left text-[12px] font-semibold text-white/55 transition hover:bg-white/8 hover:text-white/80"
          >
            <ChevronDown
              size={12}
              className={`transition ${catalogOpen ? "rotate-0" : "-rotate-90"}`}
            />
            Add to navigation
            <span className="ml-auto text-[10px] font-normal text-white/35">
              {catalog.length}
            </span>
          </button>
          {catalogOpen ? (
            <ul className="m-0 mt-1 flex list-none flex-col gap-0.5 p-0">
              {catalog.length === 0 ? (
                <li className="px-3 py-2 text-[11px] text-white/40">
                  All tools are pinned.
                </li>
              ) : (
                catalog.map((item) => {
                  const Icon = item.icon ?? MoreHorizontal;
                  return (
                    <li key={item.id}>
                      <button
                        type="button"
                        onClick={() => pinToTop(item.id)}
                        className="flex w-full items-center gap-2 rounded-[8px] px-3 py-1.5 text-left text-[13px] text-white/70 transition hover:bg-white/8 hover:text-white"
                      >
                        <Icon size={16} className="shrink-0 text-white/45" />
                        <span className="min-w-0 flex-1 truncate">
                          {item.label}
                        </span>
                        <Plus size={14} className="shrink-0 text-white/45" />
                      </button>
                    </li>
                  );
                })
              )}
            </ul>
          ) : null}
          <button
            type="button"
            onClick={reset}
            className="mt-1 w-full rounded-[8px] px-3 py-1.5 text-left text-[11px] text-white/35 transition hover:bg-white/8 hover:text-white/60"
          >
            Reset navigation
          </button>
        </div>
      </nav>

      <div className="shrink-0 border-t border-white/10 p-3">
        <button
          type="button"
          className="flex w-full items-center gap-3 rounded-full px-2.5 py-2 text-left transition hover:bg-white/8"
        >
          <span className="relative flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-white/15 text-xs font-semibold text-white">
            D
            <span className="absolute right-0 bottom-0 h-2 w-2 rounded-full border-2 border-bg-sidebar bg-green" />
          </span>
          <span className="min-w-0 flex-1 overflow-hidden">
            <span className="block truncate text-sm font-semibold text-white">
              Demo Account
            </span>
            <span className="block truncate text-xs text-white/55">
              demo@bizvoice.ai
            </span>
          </span>
          <ChevronUp className="h-4 w-4 shrink-0 text-white/45" />
        </button>
      </div>

      <ContextMenus
        menu={menu}
        setMenu={setMenu}
        groups={layout.groups}
        onClose={() => setMenu(null)}
        onUnpin={unpin}
        onMoveTo={moveTo}
        onCreateGroup={(itemId) => setPrompt({ type: "create", itemId })}
        onRenameGroup={(groupId) => {
          const g = layout.groups.find((x) => x.id === groupId);
          if (!g) return;
          setPrompt({ type: "rename", groupId, name: g.name });
        }}
        onDeleteGroup={removeGroup}
      />

      {prompt?.type === "create" ? (
        <PromptDialog
          title="Create new group"
          label="Group name"
          initial="New group"
          confirmLabel="Create"
          onCancel={() => setPrompt(null)}
          onConfirm={(name) => {
            addGroup(name, prompt.itemId);
            setPrompt(null);
          }}
        />
      ) : null}

      {prompt?.type === "rename" ? (
        <PromptDialog
          title="Rename group"
          label="Group name"
          initial={prompt.name}
          confirmLabel="Save"
          onCancel={() => setPrompt(null)}
          onConfirm={(name) => {
            rename(prompt.groupId, name);
            setPrompt(null);
          }}
        />
      ) : null}
    </aside>
  );
}
