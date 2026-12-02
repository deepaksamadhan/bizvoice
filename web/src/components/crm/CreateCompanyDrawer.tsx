"use client";

import { useEffect, useState } from "react";
import { SlideOver } from "@/components/crm/SlideOver";
import { Button } from "@/components/ui";

export type CompanyFormValues = {
  domain: string;
  name: string;
  owner_user_id: string;
  industry: string;
  company_type: string;
  city: string;
  state: string;
  postal_code: string;
  number_of_employees: string;
  lifecycle_status: string;
};

export type CompanyOwnerOption = {
  user_id: string;
  label: string;
};

const DEFAULT: CompanyFormValues = {
  domain: "",
  name: "",
  owner_user_id: "",
  industry: "",
  company_type: "",
  city: "",
  state: "",
  postal_code: "",
  number_of_employees: "",
  lifecycle_status: "lead",
};

/** HubSpot-style industry options (common set). */
const INDUSTRIES = [
  "Accounting",
  "Airlines/Aviation",
  "Alternative Dispute Resolution",
  "Alternative Medicine",
  "Animation",
  "Apparel & Fashion",
  "Architecture & Planning",
  "Arts and Crafts",
  "Automotive",
  "Aviation & Aerospace",
  "Banking",
  "Biotechnology",
  "Broadcast Media",
  "Building Materials",
  "Business Supplies and Equipment",
  "Capital Markets",
  "Chemicals",
  "Civic & Social Organization",
  "Civil Engineering",
  "Commercial Real Estate",
  "Computer & Network Security",
  "Computer Games",
  "Computer Hardware",
  "Computer Networking",
  "Computer Software",
  "Construction",
  "Consumer Electronics",
  "Consumer Goods",
  "Consumer Services",
  "Cosmetics",
  "Education Management",
  "E-Learning",
  "Electrical/Electronic Manufacturing",
  "Entertainment",
  "Environmental Services",
  "Events Services",
  "Executive Office",
  "Facilities Services",
  "Farming",
  "Financial Services",
  "Fine Art",
  "Food & Beverages",
  "Food Production",
  "Fundraising",
  "Furniture",
  "Gambling & Casinos",
  "Glass, Ceramics & Concrete",
  "Government Administration",
  "Graphic Design",
  "Health, Wellness and Fitness",
  "Higher Education",
  "Hospital & Health Care",
  "Hospitality",
  "Human Resources",
  "Import and Export",
  "Individual & Family Services",
  "Industrial Automation",
  "Information Services",
  "Information Technology and Services",
  "Insurance",
  "International Affairs",
  "International Trade and Development",
  "Internet",
  "Investment Banking",
  "Investment Management",
  "Judiciary",
  "Law Enforcement",
  "Law Practice",
  "Legal Services",
  "Legislative Office",
  "Leisure, Travel & Tourism",
  "Libraries",
  "Logistics and Supply Chain",
  "Luxury Goods & Jewelry",
  "Machinery",
  "Management Consulting",
  "Manufacturing",
  "Marketing and Advertising",
  "Market Research",
  "Mechanical or Industrial Engineering",
  "Media Production",
  "Medical Devices",
  "Medical Practice",
  "Mental Health Care",
  "Military",
  "Mining & Metals",
  "Motion Pictures and Film",
  "Museums and Institutions",
  "Music",
  "Nanotechnology",
  "Newspapers",
  "Nonprofit Organization Management",
  "Oil & Energy",
  "Online Media",
  "Outsourcing/Offshoring",
  "Package/Freight Delivery",
  "Packaging and Containers",
  "Paper & Forest Products",
  "Performing Arts",
  "Pharmaceuticals",
  "Philanthropy",
  "Photography",
  "Plastics",
  "Political Organization",
  "Primary/Secondary Education",
  "Printing",
  "Professional Training & Coaching",
  "Program Development",
  "Public Policy",
  "Public Relations and Communications",
  "Public Safety",
  "Publishing",
  "Railroad Manufacture",
  "Ranching",
  "Real Estate",
  "Recreational Facilities and Services",
  "Religious Institutions",
  "Renewables & Environment",
  "Research",
  "Restaurants",
  "Retail",
  "Security and Investigations",
  "Semiconductors",
  "Shipbuilding",
  "Sporting Goods",
  "Sports",
  "Staffing and Recruiting",
  "Supermarkets",
  "Telecommunications",
  "Textiles",
  "Think Tanks",
  "Tobacco",
  "Translation and Localization",
  "Transportation/Trucking/Railroad",
  "Utilities",
  "Venture Capital & Private Equity",
  "Veterinary",
  "Warehousing",
  "Wholesale",
  "Wine and Spirits",
  "Wireless",
  "Writing and Editing",
] as const;

const COMPANY_TYPES = [
  { value: "prospect", label: "Prospect" },
  { value: "partner", label: "Partner" },
  { value: "reseller", label: "Reseller" },
  { value: "vendor", label: "Vendor" },
  { value: "other", label: "Other" },
] as const;

const EMPLOYEE_COUNTS = [
  "1-5",
  "6-10",
  "11-25",
  "26-50",
  "51-200",
  "201-500",
  "501-1000",
  "1001-5000",
  "5001-10000",
  "10001+",
] as const;

type Props = {
  open: boolean;
  onClose: () => void;
  onSubmit: (
    values: CompanyFormValues,
    opts?: { addAnother?: boolean },
  ) => Promise<void>;
  busy?: boolean;
  defaultLifecycle?: string;
  owners?: CompanyOwnerOption[];
  defaultOwnerId?: string;
};

const fieldClass =
  "h-9 w-full rounded-[6px] border border-line px-3 text-sm outline-none focus:border-line-strong";

export function CreateCompanyDrawer({
  open,
  onClose,
  onSubmit,
  busy = false,
  defaultLifecycle,
  owners = [],
  defaultOwnerId,
}: Props) {
  const [values, setValues] = useState<CompanyFormValues>(DEFAULT);

  useEffect(() => {
    if (open) {
      setValues({
        ...DEFAULT,
        lifecycle_status: defaultLifecycle || "lead",
        owner_user_id: defaultOwnerId || "",
      });
    }
  }, [open, defaultLifecycle, defaultOwnerId]);

  const canCreate = Boolean(values.domain.trim() || values.name.trim());

  function setField<K extends keyof CompanyFormValues>(
    key: K,
    value: CompanyFormValues[K],
  ) {
    setValues((prev) => ({ ...prev, [key]: value }));
  }

  async function submitAndMaybeReset(addAnother: boolean) {
    await onSubmit(values, { addAnother });
    if (addAnother) {
      setValues({
        ...DEFAULT,
        lifecycle_status: defaultLifecycle || "lead",
        owner_user_id: defaultOwnerId || "",
      });
    }
  }

  return (
    <SlideOver
      open={open}
      title="Create Company"
      onClose={onClose}
      footer={
        <div className="flex flex-wrap items-center gap-2">
          <Button
            disabled={!canCreate || busy}
            onClick={() => void submitAndMaybeReset(false)}
          >
            Create
          </Button>
          <Button
            variant="secondary"
            disabled={!canCreate || busy}
            onClick={() => void submitAndMaybeReset(true)}
          >
            Create and add another
          </Button>
          <Button variant="ghost" onClick={onClose}>
            Cancel
          </Button>
        </div>
      }
    >
      <div className="space-y-4">
        <label className="block">
          <span className="mb-1.5 block text-sm font-medium text-text">
            Company domain name
          </span>
          <input
            className={fieldClass}
            placeholder="example.com"
            value={values.domain}
            onChange={(e) => setField("domain", e.target.value)}
            autoFocus
          />
        </label>

        <p className="text-sm text-text-muted">
          Start by entering a domain name, an account name, or both.
        </p>

        <label className="block">
          <span className="mb-1.5 block text-sm font-medium text-text">
            Company name
          </span>
          <input
            className={fieldClass}
            value={values.name}
            onChange={(e) => setField("name", e.target.value)}
          />
        </label>

        <label className="block">
          <span className="mb-1.5 block text-sm font-medium text-text">
            Company owner
          </span>
          <select
            className={fieldClass}
            value={values.owner_user_id}
            onChange={(e) => setField("owner_user_id", e.target.value)}
          >
            <option value="">No owner</option>
            {owners.map((o) => (
              <option key={o.user_id} value={o.user_id}>
                {o.label}
              </option>
            ))}
          </select>
        </label>

        <label className="block">
          <span className="mb-1.5 block text-sm font-medium text-text">
            Industry
          </span>
          <select
            className={fieldClass}
            value={values.industry}
            onChange={(e) => setField("industry", e.target.value)}
          >
            <option value="">—</option>
            {INDUSTRIES.map((s) => (
              <option key={s} value={s}>
                {s}
              </option>
            ))}
          </select>
        </label>

        <label className="block">
          <span className="mb-1.5 block text-sm font-medium text-text">Type</span>
          <select
            className={fieldClass}
            value={values.company_type}
            onChange={(e) => setField("company_type", e.target.value)}
          >
            <option value="">—</option>
            {COMPANY_TYPES.map((t) => (
              <option key={t.value} value={t.value}>
                {t.label}
              </option>
            ))}
          </select>
        </label>

        <label className="block">
          <span className="mb-1.5 block text-sm font-medium text-text">City</span>
          <input
            className={fieldClass}
            value={values.city}
            onChange={(e) => setField("city", e.target.value)}
          />
        </label>

        <label className="block">
          <span className="mb-1.5 block text-sm font-medium text-text">
            State/Region
          </span>
          <input
            className={fieldClass}
            value={values.state}
            onChange={(e) => setField("state", e.target.value)}
          />
        </label>

        <label className="block">
          <span className="mb-1.5 block text-sm font-medium text-text">
            Postal code
          </span>
          <input
            className={fieldClass}
            value={values.postal_code}
            onChange={(e) => setField("postal_code", e.target.value)}
          />
        </label>

        <label className="block">
          <span className="mb-1.5 block text-sm font-medium text-text">
            Number of employees
          </span>
          <select
            className={fieldClass}
            value={values.number_of_employees}
            onChange={(e) => setField("number_of_employees", e.target.value)}
          >
            <option value="">—</option>
            {EMPLOYEE_COUNTS.map((s) => (
              <option key={s} value={s}>
                {s}
              </option>
            ))}
          </select>
        </label>
      </div>
    </SlideOver>
  );
}
