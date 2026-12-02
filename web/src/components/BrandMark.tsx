export function BrandMark({
  size = "md",
}: {
  size?: "sm" | "md";
  onDark?: boolean;
}) {
  const box = size === "sm" ? "h-8 w-8 text-[12px]" : "h-10 w-10 text-sm";
  return (
    <span
      className={`relative inline-flex items-center justify-center rounded-full bg-brand font-semibold text-white ${box}`}
      aria-hidden
    >
      <span className="relative">BV</span>
    </span>
  );
}
