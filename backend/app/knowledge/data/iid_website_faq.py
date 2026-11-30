"""IID Website FAQ documents for knowledge ingest (reviewed 26 Nov 2026)."""

from __future__ import annotations

from typing import Any

SOURCE_NAME = "IID Website FAQ"
SOURCE_TYPE = "faq"
SOURCE_DESCRIPTION = (
    "Website-derived FAQ for Institute for Industrial Development (IID). "
    "Reviewed 26 November 2026 from https://iid.org.in / https://new.iid.org.in. "
    "Not a substitute for live policies; verify prices and availability before quoting."
)

# One chunk per Q&A (plus policy preamble) for better retrieval.
_FAQ_PAIRS: list[tuple[str, str]] = [
    (
        "RAG / answer policy",
        "Treat this as website-derived information only. Answer only from supported "
        "facts. If a detail is not stated, say it is not specified on the website and "
        "offer an IID team follow-up. Prices, plan inclusions, schemes, events, courses "
        "and contacts can change. Never guarantee loan, subsidy, franchise approval, "
        "business success or fixed delivery timelines. Do not describe IID as a "
        "government department. Executive plan industry-access count differs across "
        "pages (homepage any 2 industries vs membership any 5) — do not state the "
        "count as definitive; ask IID to confirm. Homepage may currently show no "
        "government schemes and no self-paced courses in some sections.",
    ),
    (
        "What is IID?",
        "IID stands for Institute for Industrial Development. It is an incubator "
        "supporting aspiring entrepreneurs and businesses through business guidance, "
        "industrial training, project reports, expert connections, incubation and "
        "handholding support. Website: https://new.iid.org.in/",
    ),
    (
        "Is IID associated with the Government of India?",
        "IID's website describes it as an incubator working with the Government of "
        "India’s Ministry of Micro, Small and Medium Enterprises (MSME) under a "
        "Public Private Partnership (PPP) model. It also refers to the Department of "
        "Start-ups, an initiative of the Government of Uttar Pradesh. IID is not "
        "described as a government department.",
    ),
    (
        "When was IID established?",
        "The About Us page says Samadhan Samiti was incorporated in 1999 and IID has "
        "worked under a PPP with the Ministry of MSME, Government of India, since 2017.",
    ),
    (
        "Who can approach IID?",
        "IID supports first-generation entrepreneurs, young educated youth, aspiring "
        "entrepreneurs, people planning to establish a business and unemployed youth "
        "seeking to become industry-ready through skill-development programmes.",
    ),
    (
        "What support does IID provide?",
        "Entrepreneurship development, industrial training, counselling, incubation, "
        "business planning, project reports, supplier and expert connections, "
        "government-scheme and finance guidance, workshops, webinars and mentoring.",
    ),
    (
        "Can I approach IID if I only have a business idea?",
        "Yes. IID describes support from the ideation stage through establishment of a "
        "business enterprise. Exact service or membership depends on requirements.",
    ),
    (
        "Does IID help existing businesses?",
        "Yes. Support for entrepreneurs and businesses seeking to establish, operate "
        "or grow an enterprise, including project reports, expert consultation, "
        "supplier connections and industry information.",
    ),
    (
        "What is IID's vision?",
        "To nurture entrepreneurs and industry-ready youth and contribute to Make in "
        "India, Skilled India and Digital India through education, training, "
        "technology, schemes, industrial processes and business planning.",
    ),
    (
        "What is the Business Solution section?",
        "Business Solution (व्यवसाय के अवसर) helps customers explore industry-specific "
        "business opportunities and models — manufacturing, service sector, franchise "
        "and Business on Wheel. Website describes 200+ industry-specific pathways. "
        "Some pages include Machines or Setup information for selected models. Exact "
        "setup cost, machinery list and availability depend on the selected opportunity "
        "and should be confirmed with IID.",
    ),
    (
        "What business opportunities can I explore?",
        "Homepage describes 200+ industry-specific pathways across manufacturing, "
        "services, franchise and mobile business models, plus industry-specific "
        "business opportunities through its entrepreneurship initiative.",
    ),
    (
        "What is the About IID section?",
        "About IID (IID के बारे में) covers organization background, vision, mission "
        "and role in entrepreneurship development. IID is an incubator supporting "
        "aspiring entrepreneurs — not a government department. Website describes "
        "PPP with Ministry of MSME (since 2017) and association with UP Department "
        "of Start-ups. Samadhan Samiti was incorporated in 1999.",
    ),
    (
        "What are IID Business Services?",
        "Business Services (व्यावसायिक सेवाएं) relate to establishment and compliance "
        "support described across IID pages — including GST registration support, "
        "Udyam registration support, company incorporation (listed under Corporate "
        "membership), preliminary legal and compliance guidance (Enterprise plan, "
        "excluding incorporation), supplier connect and expert consultation. Exact "
        "documents, charges and timelines are not fully published for every service — "
        "confirm with the IID team for the specific service required.",
    ),
    (
        "What Industrial Courses does IID offer?",
        "Industrial Courses (औद्योगिक पाठ्यक्रम) cover industry-oriented learning and "
        "skill development. Website also describes EDP modules, workshops, webinars "
        "and Expert Talks. Some course listings may currently show no self-paced "
        "courses available — do not claim a course is open unless the Knowledge Base "
        "or IID confirms current availability, fees, duration and certification.",
    ),
    (
        "What Workshops does IID offer?",
        "Workshop (कार्यशालाएं) covers entrepreneurship, business development and "
        "expert-led learning sessions. Homepage and programme pages mention workshops, "
        "webinars and Expert Talks. Exact dates, venues, fees and registration are "
        "not fixed in this FAQ — search for the specific workshop or offer an IID "
        "team follow-up. Do not invent upcoming schedules.",
    ),
    (
        "How many sectors and industries are listed?",
        "Homepage displays 17+ sectors, 568+ industries, 654+ suppliers and 337+ "
        "experts. These are website-displayed figures and may change.",
    ),
    (
        "What business-model categories are available?",
        "Manufacturing, Service Sector, Franchise and Business on Wheel.",
    ),
    (
        "Does IID provide machinery and setup information?",
        "Some business-solution pages include a Machines or Setup section. Details "
        "depend on the selected business model.",
    ),
    (
        "Does IID provide project reports for business ideas?",
        "IID lists prototype project reports and detailed project reports, and offers "
        "a Customized Bankable Project Report service. Type, scope, price and "
        "eligibility depend on the selected service or membership.",
    ),
    (
        "Can IID connect me with suppliers?",
        "Yes. Supplier Connect / supplier and expert connections are listed in several "
        "membership plans. Availability depends on industry and plan.",
    ),
    (
        "Can IID connect me with industry experts?",
        "Yes. Expert consultation, supplier/expert connections and expert-led talks "
        "are listed. Confirm expert, format, availability and charges with IID.",
    ),
    (
        "Does IID provide long-term mentoring?",
        "Homepage identifies long-term mentoring plus workshops and webinars. Exact "
        "duration and terms are not specified on the website.",
    ),
    (
        "What is a Detailed Project Report (DPR)?",
        "A DPR explains a proposed project. IID lists project reports across multiple "
        "sectors and offers prototype and customized bankable project-report options.",
    ),
    (
        "Does IID prepare customized bankable project reports?",
        "Yes. Bank-ready document covering project feasibility, viability and "
        "financials, prepared by Chartered Accountants. Mentions financial "
        "projections, subsidy and bank-scheme mapping, and loan-file guidance. "
        "https://new.iid.org.in/customize-bankable-report",
    ),
    (
        "Are customized reports prepared by professionals?",
        "Reports are prepared by Chartered Accountants; team includes Chartered "
        "Accountants and Company Secretaries. Confirm assigned professional and scope.",
    ),
    (
        "Does IID guarantee bank-loan approval?",
        "No. Terms state IID does not offer a loan guarantee or loan-providing service "
        "unless mutually discussed and agreed. The bank makes its own lending decision.",
    ),
    (
        "Does IID provide loans directly?",
        "IID describes project-report preparation, finance guidance, bank-scheme "
        "mapping and loan-file guidance. It is not described as a direct loan provider.",
    ),
    (
        "Does IID help with subsidy schemes?",
        "IID describes guidance and mapping related to subsidy and bank schemes and "
        "provides central and state government scheme sections. Eligibility and "
        "approval are determined by scheme authorities — not guaranteed by IID.",
    ),
    (
        "Can IID guarantee a subsidy?",
        "No. Scheme guidance and mapping only. Relevant government authority "
        "determines eligibility and approval.",
    ),
    (
        "What information is needed for a customized project report?",
        "Prepared based on information provided by the member. No universal checklist "
        "is published — ask IID for project-specific requirements.",
    ),
    (
        "How many revisions are included in a customized bankable report?",
        "Up to two revisions are included. Further corrections may attract extra charges.",
    ),
    (
        "Is a refund available after customized-report work starts?",
        "Once the service has been initiated, no refund will be made. Special cases "
        "may be considered through mutual discussion.",
    ),
    (
        "How long does a customized report take?",
        "Delivery is timely and subject to availability of required information. No "
        "fixed number of days is published — do not promise a delivery date.",
    ),
    (
        "What membership plans does IID list?",
        "Executive, Associate, Enterprise and Corporate. Categories also include "
        "Business Incubation, Startup, Franchise and Business Networking. "
        "https://new.iid.org.in/membership",
    ),
    (
        "What is the Executive membership price and benefits?",
        "Membership page: Executive ₹5,900 GST inclusive for 365 days. Benefits "
        "include prototype project report, industrial documentary, supplier and "
        "expert connect, GST and Udyam registration support, and industry-related "
        "government and finance policy knowledge sharing. Industry-access count is "
        "inconsistent across pages (do not state a definitive number).",
    ),
    (
        "What is the Associate membership price and benefits?",
        "Associate ₹11,800 GST inclusive for 365 days. Lists online access to 10 "
        "industries in a sector, prototype project report, industrial documentary, "
        "supplier connect and expert consultation, policy knowledge sharing, a "
        "bankable customized project report for projects up to ₹2 crore or EDP "
        "training, GST and Udyam registration, and free online industry-webinar access.",
    ),
    (
        "What is the Enterprise membership price and benefits?",
        "Enterprise ₹23,600 GST inclusive for 365 days. Lists access to a maximum of "
        "15 industries across two sectors, prototype reports, industrial documentaries, "
        "supplier connect and expert consultation, bankable customized project report "
        "for projects up to ₹5 crore, GST and Udyam registration, free EDP training, "
        "free online industry webinars, priority government-scheme and finance "
        "guidance, and preliminary legal and compliance guidance excluding incorporation.",
    ),
    (
        "What is the Corporate membership price and benefits?",
        "Corporate ₹59,000 GST inclusive for 365 days. Lists handholding for "
        "establishing a prime industry, access to one prime industry, prototype "
        "reports, industrial documentary, supplier and expert connect, bankable "
        "customized project report, GST and Udyam registration, company incorporation "
        "service, free EDP training, free industry webinars and policy knowledge sharing.",
    ),
    (
        "Which membership plan is best for me?",
        "Depends on business stage, industry-access needs, project size and required "
        "support. Associate is positioned for handholding for small/medium industry. "
        "Enterprise includes access across up to two sectors and report up to ₹5 crore. "
        "Corporate lists handholding for a prime industry and company-incorporation. "
        "IID should confirm suitability. Listed prices are GST inclusive; validity "
        "365 days for Executive/Associate/Enterprise/Corporate. Custom plans: contact IID.",
    ),
    (
        "Does IID offer subscriptions separately from membership?",
        "Yes. Subscription page describes automatic access, subscription cycles, "
        "plan-specific tokens and tools — separate from annual membership. "
        "https://new.iid.org.in/subscription Test Plan listed at ₹999 GST inclusive "
        "recurring monthly (verify checkout). Access starts after payment confirmed. "
        "Higher plan starts when paid; lower plan after paid period ends. Cancel from "
        "My Subscriptions before next charge.",
    ),
    (
        "What is IID's EDP Programme?",
        "EDP = Entrepreneurship Development Programme: structured modules on business "
        "planning, finance, marketing and operations; bankable DPR with expert "
        "feedback; launch/scale with scheme access, supplier connections and mentorship. "
        "Free EDP listed in Enterprise and Corporate; Associate lists report up to "
        "₹2 crore or EDP. EDP Modules page may currently say no modules available — "
        "check back. Workshops/webinars and Expert Talks are also described.",
    ),
    (
        "Does IID provide franchise opportunities?",
        "Franchise Gateway lets visitors browse brands and apply. Brands displayed have "
        "included Tally, Detailing Devils, Fairway Super Market, Berco’s, Abs Yoga, "
        "Filmshoppee, Ulfat E Biryani, Chai Sutta Bar, Khadim Footwear, Bikanervala, "
        "Westside, Haldiram’s, McDonald’s and others. No franchise approval guarantee — "
        "brand controls eligibility. https://new.iid.org.in/franchise",
    ),
    (
        "Does IID provide information about government schemes including PMEGP?",
        "Yes, central and state scheme sections. PMEGP is described as a central "
        "credit-linked subsidy scheme for self-employment and new micro-enterprises, "
        "with subsidy support of up to 35% for eligible beneficiaries — subject to "
        "official guidelines. Interest Subvention describes interest subsidies on "
        "loans to entrepreneurs/MSMEs. IID cannot confirm final eligibility; "
        "authorities decide. https://new.iid.org.in/schemes/prime-minister-s-employment-generation-programme-pmegp",
    ),
    (
        "How can I contact IID? Offices and hours?",
        "Phones: +91 7408733333 and +91 7607655555. Emails: support@iid.org.in and "
        "content@iid.org.in (Contact Us lists content@iid.org.in for Noida corporate). "
        "Hours (Noida corporate): Mon–Sat 10:00 AM–7:00 PM, Sunday closed. Head office: "
        "Samadhan Tower, 27/1/B Gokhale Marg, Lucknow – 226001. Facilitation centre: "
        "A-015, Sector J, Aliganj, Lucknow – 226024. Corporate: A-18, First Floor, "
        "Sector-6, Noida – 201301. Delhi master incubator: Multi Disciplinary Training "
        "Centre, Gandhi Darshan, Rajghat, New Delhi – 110002 (confirm before visiting). "
        "Support: https://support.iid.org.in Website: https://new.iid.org.in/",
    ),
    (
        "Does IID guarantee business success or loan acceptance?",
        "No business-success guarantee. No promise of bank acceptance or loan approval "
        "for every report. Reports are structured for financial institutions but terms "
        "state IID does not offer a loan guarantee. Only quote published prices/timelines "
        "for the exact service; otherwise say IID confirmation is needed.",
    ),
    # --- Hindi / Hinglish mirrors for voice ASR retrieval ---
    (
        "सदस्यता प्लान और फीस क्या है? Membership price Hindi",
        "IID सदस्यता (membership) प्लान: Executive ₹5,900, Associate ₹11,800, "
        "Enterprise ₹23,600, Corporate ₹59,000 — सभी GST inclusive, 365 दिन validity. "
        "लाभ प्लान के अनुसार बदलते हैं। Industry-access संख्या वेबसाइट पेजों पर अलग हो "
        "सकती है — निश्चित संख्या न बताएं। विवरण: https://new.iid.org.in/membership",
    ),
    (
        "Executive मेंबरशिप कितने की है?",
        "Executive membership ₹5,900 GST inclusive, 365 days. Prototype project report, "
        "industrial documentary, supplier/expert connect, GST और Udyam registration "
        "support शामिल। Industry-access count inconsistent — definitive number न बताएं.",
    ),
    (
        "PMEGP योजना क्या है? सरकारी स्कीम सब्सिडी",
        "PMEGP एक केंद्रीय credit-linked subsidy scheme है self-employment और नए "
        "micro-enterprises के लिए। Eligible beneficiaries के लिए subsidy support "
        "लगभग 35% तक — official guidelines के अधीन। Final eligibility और approval "
        "सरकारी authority तय करती है; IID guarantee नहीं करता। "
        "https://new.iid.org.in/schemes/prime-minister-s-employment-generation-programme-pmegp",
    ),
    (
        "IID संपर्क नंबर पता ऑफिस कैसे संपर्क करें",
        "फोन: +91 7408733333 और +91 7607655555। ईमेल: support@iid.org.in, "
        "content@iid.org.in। Noida corporate समय: सोम–शनि 10:00 AM–7:00 PM, रविवार बंद। "
        "Head office: Samadhan Tower, 27/1/B Gokhale Marg, Lucknow – 226001। "
        "Corporate: A-18, First Floor, Sector-6, Noida – 201301। "
        "Website: https://new.iid.org.in/",
    ),
    (
        "प्रोजेक्ट रिपोर्ट DPR क्या है बैंकबल रिपोर्ट",
        "DPR (Detailed Project Report) proposed project समझाता है। IID prototype और "
        "detailed/customized bankable project reports ऑफर करता है। Type, scope, price "
        "और eligibility selected service या membership पर निर्भर। Loan approval की "
        "guarantee नहीं। जरूरत: business type, location, estimated investment।",
    ),
]


def iid_faq_documents() -> list[dict[str, Any]]:
    return [
        {
            "title": title,
            "text": body,
            "source": SOURCE_NAME,
        }
        for title, body in _FAQ_PAIRS
    ]
