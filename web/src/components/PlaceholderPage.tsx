import Link from "next/link";
import { PageHeader } from "@/components/PageHeader";
import { StatusPill } from "@/components/StatusPill";

export function PlaceholderPage({
  title,
  description,
}: {
  title: string;
  description: string;
}) {
  return (
    <div>
      <PageHeader title={title} description={description} />
      <div className="card-soft p-8">
        <StatusPill tone="warn">Coming soon</StatusPill>
        <p className="mt-4 max-w-xl text-sm leading-relaxed text-text-muted">
          Static placeholder in the product console. Build the Python API first, then wire
          this screen. Voice is the priority module.
        </p>
        <Link
          href="/app/voice"
          className="mt-5 inline-flex rounded-full bg-primary px-4 py-2.5 text-sm font-bold text-white shadow-[var(--shadow)]"
        >
          Go to Calls / Voice
        </Link>
      </div>
    </div>
  );
}
