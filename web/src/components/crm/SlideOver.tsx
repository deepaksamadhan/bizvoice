"use client";

import {
  Sheet,
  SheetBody,
  SheetContent,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/Sheet";
import { cn } from "@/lib/cn";

type Props = {
  open: boolean;
  title: string;
  onClose: () => void;
  children: React.ReactNode;
  footer?: React.ReactNode;
  widthClass?: string;
};

export function SlideOver({
  open,
  title,
  onClose,
  children,
  footer,
  widthClass = "max-w-md",
}: Props) {
  return (
    <Sheet open={open} onOpenChange={(next) => !next && onClose()}>
      <SheetContent side="right" className={cn(widthClass)} showClose>
        <SheetHeader className="px-5 py-4">
          <SheetTitle className="text-[18px] font-medium text-text">
            {title}
          </SheetTitle>
        </SheetHeader>
        <SheetBody className="px-5 py-4">{children}</SheetBody>
        {footer ? (
          <footer className="shrink-0 border-t border-line bg-bg-muted px-5 py-4">
            {footer}
          </footer>
        ) : null}
      </SheetContent>
    </Sheet>
  );
}
