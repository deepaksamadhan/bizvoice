"use client";

import { Link2, Mail, Phone, Sparkles, Trash2 } from "lucide-react";
import { RecordHeaderCard, RecordQuickActions, type ComposerType } from "@/components/crm";
import type { ContactDetail } from "@/lib/api/crm";

type Props = {
  contact: ContactDetail;
  name: string;
  dialBusy: boolean;
  onCompose: (type: ComposerType) => void;
  onEnrich: () => void;
  onDelete: () => void;
};

/** Left-column profile: header card with Actions menu and the six quick actions. */
export function ContactProfile({ contact, name, dialBusy, onCompose, onEnrich, onDelete }: Props) {
  const primaryCompany = contact.companies?.find((c) => c.is_primary);
  return (
    <RecordHeaderCard
      backHref="/app/contacts"
      backLabel="Contacts"
      title={name}
      subtitle={primaryCompany?.name || contact.company}
      email={contact.email}
      menu={[
        {
          id: "copy",
          label: "Copy link",
          icon: <Link2 className="h-4 w-4" />,
          onSelect: () => void navigator.clipboard?.writeText(window.location.href),
        },
        { id: "enrich", label: "Enrich", icon: <Sparkles className="h-4 w-4" />, onSelect: onEnrich },
        {
          id: "delete",
          label: "Delete contact",
          icon: <Trash2 className="h-4 w-4" />,
          danger: true,
          onSelect: onDelete,
        },
      ]}
    >
      <RecordQuickActions
        onAction={onCompose}
        busy={{ call: dialBusy }}
        more={[
          {
            id: "log-call",
            label: "Log call",
            icon: <Phone className="h-4 w-4" />,
            onSelect: () => onCompose("call"),
          },
          {
            id: "log-email",
            label: "Log email",
            icon: <Mail className="h-4 w-4" />,
            onSelect: () => onCompose("email"),
          },
          { id: "enrich", label: "Enrich", icon: <Sparkles className="h-4 w-4" />, onSelect: onEnrich },
        ]}
      />
    </RecordHeaderCard>
  );
}
