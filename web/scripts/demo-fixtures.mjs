// Made-up data for screenshots only. Shapes match the FastAPI responses in
// backend/api/app.py and backend/api/work_orders.py. Nothing here is used by
// the real app.

const MAPLE = "11111111-1111-1111-1111-111111111111";
const RIVER = "22222222-2222-2222-2222-222222222222";

export const me = {
  id: "aaaaaaaa-0000-0000-0000-000000000001",
  email: "manager.maple@example.com",
  full_name: "Dana Kim",
  role: "manager",
  properties: [
    { id: MAPLE, name: "Maple Court Apartments" },
    { id: RIVER, name: "Riverside Townhomes" },
  ],
  can_upload: true,
  can_upload_company_wide: false,
};

export const staffMe = { ...me, email: "staff.maple@example.com", full_name: "Jordan Lee", role: "staff", properties: [me.properties[0]], can_upload: false };

const doc = (id, title, extra = {}) => ({
  id,
  title,
  doc_type: "policy",
  audience: "tenant",
  min_role: "staff",
  version: 1,
  is_current: true,
  effective_date: "2026-01-01",
  status: "ready",
  mime_type: "application/pdf",
  page_count: 3,
  created_at: "2026-12-06T15:00:00Z",
  property_id: null,
  property_name: null,
  chunk_count: 6,
  ...extra,
});

const WORD = "application/vnd.openxmlformats-officedocument.wordprocessingml.document";

export const documents = [
  doc("d01", "Lease renewal policy", { doc_type: "policy", audience: "staff", page_count: 2, chunk_count: 5 }),
  doc("d02", "Maintenance and emergency procedure", { doc_type: "procedure", audience: "staff", effective_date: "2026-01-15", page_count: 4, chunk_count: 11 }),
  doc("d03", "Maple Court pet rules", { property_id: MAPLE, property_name: "Maple Court Apartments", mime_type: WORD, page_count: null, chunk_count: 4 }),
  doc("d04", "Move-in, move-out and security deposits", { page_count: 3, chunk_count: 8 }),
  doc("d05", "Pet policy", { page_count: 2, chunk_count: 6 }),
  doc("d06", "Rent and late fee policy", { version: 2, page_count: 2, chunk_count: 7 }),
  doc("d06old", "Rent and late fee policy", { version: 1, is_current: false, effective_date: "2024-01-01", page_count: 2, chunk_count: 7, created_at: "2026-12-06T14:58:00Z" }),
  doc("d07", "Riverside parking rules", { property_id: RIVER, property_name: "Riverside Townhomes", mime_type: WORD, page_count: null, chunk_count: 3 }),
  doc("d08", "Tenant handbook", { page_count: 9, chunk_count: 24 }),
  doc("d09", "Vendor rates and contracts", { doc_type: "other", audience: "staff", min_role: "manager", page_count: 2, chunk_count: 5 }),
  doc("d10", "Winter operations procedure", { doc_type: "procedure", audience: "staff", effective_date: "2025-10-01", page_count: 3, chunk_count: 7 }),
  doc("d11", "Work order lifecycle", { doc_type: "procedure", audience: "staff", effective_date: "2026-01-15", mime_type: WORD, page_count: null, chunk_count: 6 }),
  doc("d12", "Pest control procedure (scan)", { doc_type: "procedure", audience: "staff", status: "needs_ocr", page_count: 2, chunk_count: 0 }),
];

const hit = (chunk_id, document_id, section_path, pages, content, similarity, extra = {}) => ({
  chunk_id,
  source_id: `S${chunk_id}`,
  citation: `S${chunk_id}: ${section_path}${pages ? `, ${pages}` : ""}`,
  document_id,
  document_title: section_path.split(" > ")[0],
  document_version: 2,
  effective_date: "2026-01-01",
  property_name: null,
  section_path,
  pages,
  content,
  similarity,
  all_words_match: false,
  ...extra,
});

export const searchLateFee = {
  question: "Rent came in on the 7th. What late fee do we charge on $1,450?",
  strong: true,
  hits: [
    hit(26, "d06", "Rent and late fee policy > Late fees", "p. 1",
      "If rent is late, one late fee of 8% of the overdue rent is charged on the 6th day of the month. For example, if $1,450 of rent is overdue, the late fee is $116. There are no daily late fees, and no more than one late fee is charged for any month.\n\nLate fees are never charged on unpaid fees, utilities or charge-backs: only on overdue rent.",
      0.912),
    hit(25, "d06", "Rent and late fee policy > When rent is due", "p. 1",
      "Rent is due in full on the 1st day of each month. Rent is late if it has not been received by 11:59 p.m. on the 5th day of the month.",
      0.893),
    hit(30, "d06", "Rent and late fee policy > Waiving a late fee", "p. 2",
      "A property manager may waive one late fee per tenant in any 12-month period, for example after a bank error or a documented emergency. Waivers must be recorded in the tenant's account notes with the reason.",
      0.871),
    hit(118, "d08", "Tenant handbook > Rent and payments", "p. 4",
      "Rent is due on the 1st. Pay through the tenant portal by bank transfer at no cost, or by card with a processor fee. If you can't pay in full, ask the office for a written payment plan before the 5th.",
      0.858, { document_version: 1 }),
  ],
};

export const searchNoMatch = { question: "Can tenants pay rent in Bitcoin?", strong: false, hits: [] };

// Times relative to now, so "respond in 42 min" reads naturally in any screenshot.
const hours = (h) => new Date(Date.now() + h * 3600e3).toISOString();

const wo = (n, extra) => ({
  id: `wo-${n}`,
  number: n,
  label: `WO-${String(n).padStart(4, "0")}`,
  status: "pending_review",
  category: null,
  source: "web_form",
  matched_rule: null,
  rule_section: "Maintenance and emergency procedure > Urgency levels",
  rule_source_id: "S41",
  decision_note: null,
  decided_at: null,
  property_id: MAPLE,
  property_name: "Maple Court Apartments",
  contact_email: null,
  overdue_reason: null,
  events: [{ from_status: null, to_status: "pending_review", actor_label: "n8n intake", note: null, created_at: extra.created_at }],
  ...extra,
});

export const workOrders = {
  available: true,
  status: "pending_review",
  can_decide: true,
  counts: { new: 0, pending_review: 3, approved: 4, assigned: 2, completed: 17, rejected: 1 },
  work_orders: [
    wo(1042, {
      urgency: "emergency",
      category: "Water leak",
      description: "Water is dripping from the bathroom ceiling and spreading across the floor. It started about 20 minutes ago and is getting faster.",
      matched_rule: "Emergency: water leak",
      unit_number: "3B",
      tenant_name: "Priya Shah",
      contact_phone: "(612) 555-0148",
      created_at: hours(-0.3),
      respond_by: hours(0.7),
      on_site_by: hours(3.7),
    }),
    wo(1041, {
      urgency: "urgent",
      category: "No hot water",
      description: "No hot water since this morning. The water heater closet is making a clicking sound.",
      matched_rule: "Urgent: no hot water",
      source: "claude",
      unit_number: "1A",
      tenant_name: "Marcus Webb",
      contact_phone: "(612) 555-0190",
      property_id: RIVER,
      property_name: "Riverside Townhomes",
      created_at: hours(-2),
      respond_by: hours(2),
      on_site_by: hours(22),
    }),
    wo(1039, {
      urgency: "routine",
      category: "Dripping faucet",
      description: "Kitchen faucet drips all the time, even when fully closed.",
      matched_rule: "Routine: dripping faucet",
      source: "email",
      unit_number: "2C",
      tenant_name: "Ana Torres",
      contact_phone: null,
      contact_email: "ana.t@example.com",
      created_at: hours(-20),
      respond_by: hours(4),
      on_site_by: hours(96),
    }),
  ],
};

export const workOrdersEmpty = { ...workOrders, counts: { ...workOrders.counts, pending_review: 0 }, work_orders: [] };

export const options = {
  doc_types: ["policy", "procedure", "form", "lease", "other"],
  audiences: ["tenant", "staff", "vendor"],
  roles: ["staff", "manager", "admin"],
  file_types: [".pdf", ".docx", ".md", ".txt"],
  max_upload_mb: 20,
};
