import type { ReactNode } from "react";

type Tone = "neutral" | "green" | "orange" | "teal" | "violet" | "pink" | "alert";

const tones: Record<Tone, string> = {
  neutral: "bg-bg-muted text-text-muted border-line",
  green: "bg-green-soft text-green border-transparent",
  orange: "bg-orange-soft text-orange border-transparent",
  teal: "bg-cyan-soft text-cyan border-transparent",
  violet: "bg-violet-soft text-violet border-transparent",
  pink: "bg-pink-soft text-pink border-transparent",
  alert: "bg-alert-soft text-alert border-transparent",
};

export function Badge({
  tone = "neutral",
  className = "",
  children,
}: {
  tone?: Tone;
  className?: string;
  children?: ReactNode;
}) {
  return (
    <span
      className={`inline-flex items-center rounded-[6px] border px-2 py-0.5 text-xs font-normal ${tones[tone]} ${className}`}
    >
      {children}
    </span>
  );
}
