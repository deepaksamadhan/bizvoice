import type { ButtonHTMLAttributes, ReactNode } from "react";

type Variant = "primary" | "secondary" | "ghost" | "danger";

const variants: Record<Variant, string> = {
  primary:
    "border border-primary bg-primary text-white hover:bg-primary-hover hover:border-primary-hover",
  secondary:
    "border border-line-strong bg-white text-text hover:bg-bg-muted",
  ghost:
    "border border-transparent bg-transparent text-text-muted hover:bg-bg-muted hover:text-text",
  danger:
    "border border-alert bg-alert text-white hover:opacity-90",
};

export function Button({
  variant = "primary",
  className = "",
  children,
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: Variant;
  children?: ReactNode;
}) {
  return (
    <button
      type="button"
      className={`inline-flex h-9 items-center justify-center gap-1.5 rounded-full px-4 text-sm font-normal transition disabled:cursor-not-allowed disabled:opacity-50 ${variants[variant]} ${className}`}
      {...props}
    >
      {children}
    </button>
  );
}
