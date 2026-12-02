"use client";

import type { ReactNode } from "react";

type Props = {
  profile: ReactNode;
  activity: ReactNode;
  associations: ReactNode;
};

/**
 * HubSpot-style 3-pane record layout on the gray canvas: separate white cards in
 * a 360px left column, flexible middle and 340px right column. Below `xl` the
 * right column drops under the middle one.
 */
export function RecordDetailShell({ profile, activity, associations }: Props) {
  return (
    <div className="grid gap-4 lg:grid-cols-[minmax(300px,360px)_minmax(0,1fr)] xl:grid-cols-[360px_minmax(0,1fr)_340px]">
      <aside className="min-w-0 space-y-4 lg:row-span-2 xl:row-span-1 xl:sticky xl:top-4 xl:max-h-[calc(100vh-6rem)] xl:self-start xl:overflow-y-auto">
        {profile}
      </aside>
      <section className="min-w-0">{activity}</section>
      <aside className="min-w-0 space-y-4 xl:sticky xl:top-4 xl:max-h-[calc(100vh-6rem)] xl:self-start xl:overflow-y-auto">
        {associations}
      </aside>
    </div>
  );
}
