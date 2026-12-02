import type { HTMLAttributes, ReactNode } from "react";

export function Panel({
  className = "",
  children,
  ...props
}: HTMLAttributes<HTMLDivElement> & { children?: ReactNode }) {
  return (
    <div
      className={`rounded-2xl bg-bg-card shadow-[var(--shadow)] ${className}`}
      style={{ borderRadius: "var(--radius-md)" }}
      {...props}
    >
      {children}
    </div>
  );
}
