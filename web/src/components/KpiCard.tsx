"use client";

import { motion } from "framer-motion";
import type { LucideIcon } from "lucide-react";

const tones = {
  blue: {
    icon: "bg-[#D0E8F5] text-info",
    stroke: "#016DE1",
    fill: "rgba(1,109,225,0.12)",
  },
  violet: {
    icon: "bg-violet-soft text-violet",
    stroke: "#7D53E9",
    fill: "rgba(125,83,233,0.12)",
  },
  green: {
    icon: "bg-green-soft text-green",
    stroke: "#00823A",
    fill: "rgba(0,130,58,0.12)",
  },
  orange: {
    icon: "bg-orange-soft text-orange",
    stroke: "#C93700",
    fill: "rgba(201,55,0,0.12)",
  },
} as const;

const sparkPaths = {
  blue: "M0,28 C12,24 18,10 30,14 C42,18 48,8 60,12 C72,16 80,6 96,8",
  violet: "M0,22 C14,26 22,12 34,16 C46,20 54,6 68,10 C80,14 88,4 96,6",
  green: "M0,26 C10,20 20,28 32,18 C44,8 56,16 68,10 C80,4 88,12 96,6",
  orange: "M0,24 C12,18 24,26 36,16 C48,8 60,18 72,12 C84,6 90,14 96,10",
} as const;

export function KpiCard({
  label,
  value,
  hint,
  icon: Icon,
  tone = "blue",
  delay = 0,
}: {
  label: string;
  value: string;
  hint?: string;
  icon: LucideIcon;
  tone?: keyof typeof tones;
  delay?: number;
}) {
  const t = tones[tone];
  return (
    <motion.div
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.35, delay, ease: "easeOut" }}
      className="card relative overflow-hidden p-5"
    >
      <div className="relative flex items-start justify-between gap-3">
        <div>
          <p className="text-sm text-text-muted">{label}</p>
          <p className="display mt-2 text-[28px] leading-none font-medium tracking-tight text-text">
            {value}
          </p>
          {hint ? <p className="mt-2.5 text-xs text-green">{hint}</p> : null}
        </div>
        <span
          className={`inline-flex h-10 w-10 items-center justify-center rounded-full ${t.icon}`}
        >
          <Icon className="h-5 w-5" />
        </span>
      </div>
      <svg viewBox="0 0 96 32" className="relative mt-4 h-11 w-full" aria-hidden>
        <path d={`${sparkPaths[tone]} L96,32 L0,32 Z`} fill={t.fill} />
        <path
          d={sparkPaths[tone]}
          fill="none"
          stroke={t.stroke}
          strokeWidth="2"
          strokeLinecap="round"
        />
      </svg>
    </motion.div>
  );
}
