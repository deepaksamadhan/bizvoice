import type { ButtonHTMLAttributes, ReactNode } from "react";

export function IconButton({
  className = "",
  children,
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & { children?: ReactNode }) {
  return (
    <button
      type="button"
      className={`inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-full border border-line-strong bg-white text-text-muted transition hover:bg-bg-muted hover:text-text disabled:opacity-50 ${className}`}
      {...props}
    >
      {children}
    </button>
  );
}
