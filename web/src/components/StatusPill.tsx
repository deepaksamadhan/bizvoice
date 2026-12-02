const tones = {
  success: "bg-green-soft text-green border-transparent",
  info: "bg-[#D0E8F5] text-info border-transparent",
  warn: "bg-orange-soft text-orange border-transparent",
  violet: "bg-violet-soft text-violet border-transparent",
  muted: "bg-bg-muted text-text-muted border-line",
} as const;

export function StatusPill({
  children,
  tone = "muted",
}: {
  children: React.ReactNode;
  tone?: keyof typeof tones;
}) {
  return (
    <span
      className={`inline-flex items-center rounded-[6px] border px-2.5 py-0.5 text-xs font-normal ${tones[tone]}`}
    >
      {children}
    </span>
  );
}
