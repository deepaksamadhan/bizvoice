"use client";

import {
  ChevronUp,
  Columns3,
  Filter,
  LayoutGrid,
  List,
  Search,
  Settings2,
  SlidersHorizontal,
} from "lucide-react";
import { Button, IconButton } from "@/components/ui";

function ChevronUpIcon() {
  return <ChevronUp className="h-4 w-4" />;
}

type Props = {
  search: string;
  onSearchChange: (value: string) => void;
  onSearchSubmit?: () => void;
  viewType: "table" | "board";
  onViewTypeChange: (type: "table" | "board") => void;
  onOpenFilters?: () => void;
  filterCount?: number;
  filtersPressed?: boolean;
  onOpenSort?: () => void;
  sortLabel?: string;
  onOpenSettings?: () => void;
  onCollapseHeader?: () => void;
  searchInputRef?: React.RefObject<HTMLInputElement | null>;
  quickFilters?: React.ReactNode;
  actions?: React.ReactNode;
  placeholder?: string;
};

export function CrmToolbar({
  search,
  onSearchChange,
  onSearchSubmit,
  viewType,
  onViewTypeChange,
  onOpenFilters,
  filterCount = 0,
  filtersPressed = false,
  onOpenSort,
  sortLabel,
  onOpenSettings,
  onCollapseHeader,
  searchInputRef,
  quickFilters,
  actions,
  placeholder = "Search ( / )",
}: Props) {
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        <div className="relative max-w-sm min-w-[200px] flex-1">
          <Search className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-text-soft" />
          <input
            ref={searchInputRef}
            className="h-9 w-full rounded-full border border-line bg-white pr-3 pl-9 text-sm outline-none placeholder:text-text-soft focus:border-line-strong"
            placeholder={placeholder}
            value={search}
            onChange={(e) => onSearchChange(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter") onSearchSubmit?.();
            }}
          />
        </div>
        {onOpenFilters ? (
          <Button
            variant="secondary"
            onClick={onOpenFilters}
            className={filtersPressed || filterCount > 0 ? "border-primary bg-primary-soft text-primary" : ""}
          >
            <Filter className="h-4 w-4" />
            {filterCount > 0 ? `Filter (${filterCount})` : "Filter"}
          </Button>
        ) : null}
        {onOpenSort ? (
          <Button
            variant="secondary"
            onClick={onOpenSort}
            onMouseDown={(e) => e.stopPropagation()}
          >
            <SlidersHorizontal className="h-4 w-4" />
            {sortLabel ? `Sort · ${sortLabel}` : "Sort by"}
          </Button>
        ) : null}
        <div className="inline-flex h-9 overflow-hidden rounded-full border border-line-strong bg-white">
          <button
            type="button"
            onClick={() => onViewTypeChange("table")}
            className={`inline-flex h-full items-center gap-1 px-3 text-sm transition ${
              viewType === "table"
                ? "bg-bg-muted text-text"
                : "text-text-muted hover:bg-bg-muted"
            }`}
            aria-label="Table view"
          >
            <List className="h-4 w-4" />
          </button>
          <button
            type="button"
            onClick={() => onViewTypeChange("board")}
            className={`inline-flex h-full items-center gap-1 border-l border-line px-3 text-sm transition ${
              viewType === "board"
                ? "bg-bg-muted text-text"
                : "text-text-muted hover:bg-bg-muted"
            }`}
            aria-label="Board view"
          >
            <LayoutGrid className="h-4 w-4" />
          </button>
        </div>
        {onOpenSettings ? (
          <IconButton onClick={onOpenSettings} aria-label="View settings">
            <Settings2 className="h-4 w-4" />
          </IconButton>
        ) : null}
        {onCollapseHeader ? (
          <IconButton onClick={onCollapseHeader} aria-label="Collapse header">
            <ChevronUpIcon />
          </IconButton>
        ) : null}
        <div className="ml-auto flex items-center gap-2">{actions}</div>
      </div>
      {quickFilters ? (
        <div className="flex flex-wrap items-center gap-2">
          <Columns3 className="h-3.5 w-3.5 text-text-soft" />
          {quickFilters}
        </div>
      ) : null}
    </div>
  );
}
