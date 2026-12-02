"use client";

const bars = [18, 28, 42, 56, 38, 64, 48, 72, 40, 58, 34, 66, 44, 52, 30, 60, 36, 48, 26, 40];

export function Waveform({ className = "" }: { className?: string }) {
  return (
    <div className={`flex h-24 items-end justify-center gap-1.5 ${className}`} aria-hidden>
      {bars.map((h, i) => (
        <span
          key={i}
          className="wave-bar w-1.5 rounded-full bg-primary"
          style={{
            height: `${h}%`,
            animationDelay: `${(i % 8) * 0.08}s`,
          }}
        />
      ))}
    </div>
  );
}
