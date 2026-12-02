"use client";

import Link from "next/link";
import { motion } from "framer-motion";
import { ArrowRight, Bot, MessageSquare, PhoneCall } from "lucide-react";
import { BrandMark } from "@/components/BrandMark";
import { Waveform } from "@/components/Waveform";
import { Button } from "@/components/ui";

const modules = [
  {
    icon: PhoneCall,
    title: "BizVoice",
    text: "AI phone agents on Vobiz + OpenAI Realtime.",
    color: "bg-[#D0E8F5] text-info",
  },
  {
    icon: MessageSquare,
    title: "BizChat",
    text: "Multi-tenant WhatsApp inbox and templates.",
    color: "bg-green-soft text-green",
  },
  {
    icon: Bot,
    title: "BizAgent",
    text: "Tool-using agents for CRM automation.",
    color: "bg-violet-soft text-violet",
  },
];

export default function HomePage() {
  return (
    <div className="app-canvas relative min-h-screen overflow-hidden">
      <div className="relative z-[1] mx-auto flex min-h-screen max-w-6xl flex-col px-6 py-8">
        <header
          className="flex items-center justify-between border border-line bg-bg-card px-4 py-3 shadow-[var(--shadow)]"
          style={{ borderRadius: "var(--radius-md)" }}
        >
          <div className="flex items-center gap-3">
            <BrandMark />
            <div>
              <div className="display text-lg font-medium tracking-tight">BizVoice</div>
              <div className="text-[11px] text-text-soft">AI Platform</div>
            </div>
          </div>
          <Link href="/login">
            <Button>Sign in</Button>
          </Link>
        </header>

        <main className="grid flex-1 items-center gap-10 py-14 lg:grid-cols-[1.15fr_0.85fr]">
          <motion.div
            initial={{ opacity: 0, y: 12 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.4 }}
          >
            <p className="mb-3 text-xs font-medium text-primary">Product Console</p>
            <h1 className="display text-5xl leading-[1.02] font-medium tracking-tight text-text sm:text-6xl">
              Biz<span className="text-primary">Voice</span>
            </h1>
            <p className="mt-5 max-w-xl text-lg leading-relaxed text-text-muted">
              AI calling and CRM console — charcoal navigation, clean object views, ready
              to sell as SaaS and plug into Biz CRM.
            </p>
            <div className="mt-8 flex flex-wrap gap-3">
              <Link href="/app">
                <Button className="h-10 px-5">
                  Enter dashboard
                  <ArrowRight className="h-4 w-4" />
                </Button>
              </Link>
              <Link
                href="/app/voice"
                className="inline-flex h-10 items-center gap-2 rounded-full border border-line-strong bg-white px-5 text-sm text-text"
              >
                View calls
              </Link>
            </div>
          </motion.div>

          <motion.div
            initial={{ opacity: 0, scale: 0.98 }}
            animate={{ opacity: 1, scale: 1 }}
            transition={{ duration: 0.4, delay: 0.08 }}
            className="bg-bg-sidebar p-7 text-white shadow-[var(--shadow-lg)]"
            style={{ borderRadius: "var(--radius-md)" }}
          >
            <div className="mb-6 flex items-center justify-between">
              <div>
                <p className="text-xs text-white/55">Voice preview</p>
                <p className="mt-1 display text-xl font-medium">Alex AI is ready</p>
              </div>
              <span className="live-dot h-3 w-3 rounded-full bg-green" />
            </div>
            <Waveform />
            <div className="mt-8 grid grid-cols-3 gap-3">
              {modules.map((mod) => {
                const Icon = mod.icon;
                return (
                  <div
                    key={mod.title}
                    className="rounded-[6px] bg-white/8 p-3 ring-1 ring-white/10"
                  >
                    <span
                      className={`inline-flex h-8 w-8 items-center justify-center rounded-full ${mod.color}`}
                    >
                      <Icon className="h-4 w-4" />
                    </span>
                    <p className="mt-3 text-xs font-medium">{mod.title}</p>
                  </div>
                );
              })}
            </div>
          </motion.div>
        </main>
      </div>
    </div>
  );
}
