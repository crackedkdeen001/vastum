// Fixture data returned by all API modules when VITE_DEMO_MODE=true.
// No imports from API modules — plain objects, TypeScript checks shapes at usage sites.

const FAC = 'facility-vastum-demo'
const TS = (d: string) => `${d}T12:00:00.000Z`

// ─── Department IDs ───────────────────────────────────────────────────────────
export const DID = {
  pharmacy:    'dept-d101',
  icu:         'dept-d102',
  surgery:     'dept-d103',
  opd:         'dept-d104',
  emergency:   'dept-d105',
  paediatrics: 'dept-d106',
  lab:         'dept-d107',
  maternity:   'dept-d108',
}

// ─── Item IDs ─────────────────────────────────────────────────────────────────
export const IID = {
  paracetamol:    'item-d101',
  amoxicillin:    'item-d102',
  metronidazole:  'item-d103',
  artesunate:     'item-d104',
  ceftriaxone:    'item-d105',
  diazepam:       'item-d106',
  oxytocin:       'item-d107',
  ors:            'item-d108',
  gloves:         'item-d109',
  cannula:        'item-d110',
  syringe:        'item-d111',
  n95mask:        'item-d112',
  gauze:          'item-d113',
  glucoseStrip:   'item-d114',
  malariaRdt:     'item-d115',
  pregnancyStrip: 'item-d116',
  pulseOx:        'item-d117',
  thermometer:    'item-d118',
  nebulizerMask:  'item-d119',
  bpCuff:         'item-d120',
}

// ─── Supplier IDs ─────────────────────────────────────────────────────────────
export const SID = {
  pharmacare:  'supp-d101',
  medex:       'supp-d102',
  healthfirst: 'supp-d103',
  biomed:      'supp-d104',
  surgemed:    'supp-d105',
}

// ─── Departments ──────────────────────────────────────────────────────────────
export const DEMO_DEPARTMENTS = {
  data: [
    { id: DID.pharmacy,    facility_id: FAC, name: 'Pharmacy',             is_active: true,  version: 1, created_at: TS('2026-01-01'), updated_at: TS('2026-01-01') },
    { id: DID.icu,         facility_id: FAC, name: 'ICU',                  is_active: true,  version: 1, created_at: TS('2026-01-01'), updated_at: TS('2026-01-01') },
    { id: DID.surgery,     facility_id: FAC, name: 'Surgery',              is_active: true,  version: 1, created_at: TS('2026-01-01'), updated_at: TS('2026-01-01') },
    { id: DID.opd,         facility_id: FAC, name: 'Outpatient Department', is_active: true, version: 1, created_at: TS('2026-01-01'), updated_at: TS('2026-01-01') },
    { id: DID.emergency,   facility_id: FAC, name: 'Emergency & Trauma',   is_active: true,  version: 1, created_at: TS('2026-01-01'), updated_at: TS('2026-01-01') },
    { id: DID.paediatrics, facility_id: FAC, name: 'Paediatrics',          is_active: true,  version: 1, created_at: TS('2026-01-01'), updated_at: TS('2026-01-01') },
    { id: DID.lab,         facility_id: FAC, name: 'Laboratory',           is_active: true,  version: 1, created_at: TS('2026-01-01'), updated_at: TS('2026-01-01') },
    { id: DID.maternity,   facility_id: FAC, name: 'Maternity',            is_active: true,  version: 1, created_at: TS('2026-01-01'), updated_at: TS('2026-01-01') },
  ],
  next_cursor: null as string | null,
}

// ─── Items ────────────────────────────────────────────────────────────────────
const BASE = { facility_id: FAC, is_active: true, version: 1, pack_size: null, shelf_life_days: null, waste_weight_grams: null, lead_time_days: 7, created_at: TS('2026-01-01'), updated_at: TS('2026-01-01') }

export const DEMO_ITEMS = {
  data: [
    { ...BASE, id: IID.paracetamol,    name: 'Paracetamol 500mg',          category: 'drug'       as const, base_unit: 'tabs',     reorder_level: 500  },
    { ...BASE, id: IID.amoxicillin,    name: 'Amoxicillin 250mg',          category: 'drug'       as const, base_unit: 'caps',     reorder_level: 300  },
    { ...BASE, id: IID.metronidazole,  name: 'Metronidazole 400mg',        category: 'drug'       as const, base_unit: 'tabs',     reorder_level: 200  },
    { ...BASE, id: IID.artesunate,     name: 'Artesunate 60mg Injection',  category: 'drug'       as const, base_unit: 'vials',    reorder_level: 100  },
    { ...BASE, id: IID.ceftriaxone,    name: 'Ceftriaxone 1g Injection',   category: 'drug'       as const, base_unit: 'vials',    reorder_level: 150  },
    { ...BASE, id: IID.diazepam,       name: 'Diazepam 5mg/ml Injection',  category: 'drug'       as const, base_unit: 'ampoules', reorder_level: 50   },
    { ...BASE, id: IID.oxytocin,       name: 'Oxytocin 10IU Injection',    category: 'drug'       as const, base_unit: 'ampoules', reorder_level: 100  },
    { ...BASE, id: IID.ors,            name: 'Oral Rehydration Salts',     category: 'drug'       as const, base_unit: 'sachets',  reorder_level: 500  },
    { ...BASE, id: IID.gloves,         name: 'Surgical Gloves (Sterile)',  category: 'consumable' as const, base_unit: 'pairs',    reorder_level: 500  },
    { ...BASE, id: IID.cannula,        name: 'IV Cannula 20G',             category: 'consumable' as const, base_unit: 'units',    reorder_level: 300  },
    { ...BASE, id: IID.syringe,        name: 'Syringe 5ml with Needle',   category: 'consumable' as const, base_unit: 'units',    reorder_level: 1000 },
    { ...BASE, id: IID.n95mask,        name: 'N95 Face Mask',              category: 'consumable' as const, base_unit: 'units',    reorder_level: 500  },
    { ...BASE, id: IID.gauze,          name: 'Gauze Swabs 10x10cm',       category: 'consumable' as const, base_unit: 'units',    reorder_level: 200  },
    { ...BASE, id: IID.glucoseStrip,   name: 'Blood Glucose Test Strips', category: 'reagent'    as const, base_unit: 'strips',   reorder_level: 200  },
    { ...BASE, id: IID.malariaRdt,     name: 'Malaria RDT Kit',           category: 'reagent'    as const, base_unit: 'kits',     reorder_level: 150  },
    { ...BASE, id: IID.pregnancyStrip, name: 'Pregnancy Test Strip',      category: 'reagent'    as const, base_unit: 'strips',   reorder_level: 100  },
    { ...BASE, id: IID.pulseOx,        name: 'Pulse Oximeter',            category: 'equipment'  as const, base_unit: 'units',    reorder_level: 5    },
    { ...BASE, id: IID.thermometer,    name: 'Digital Thermometer',       category: 'equipment'  as const, base_unit: 'units',    reorder_level: 10   },
    { ...BASE, id: IID.nebulizerMask,  name: 'Adult Nebulizer Mask',      category: 'equipment'  as const, base_unit: 'units',    reorder_level: 20   },
    { ...BASE, id: IID.bpCuff,         name: 'Adult BP Cuff',             category: 'equipment'  as const, base_unit: 'units',    reorder_level: 10   },
  ],
  next_cursor: null as string | null,
}

// ─── Suppliers ────────────────────────────────────────────────────────────────
export const DEMO_SUPPLIERS = {
  data: [
    { id: SID.pharmacare,  facility_id: FAC, name: 'PharmaCare Nigeria Ltd',   phone: '+234-801-234-5678', is_active: true, version: 1, created_at: TS('2026-01-01'), updated_at: TS('2026-01-01') },
    { id: SID.medex,       facility_id: FAC, name: 'Medex Supplies Co.',        phone: '+234-802-345-6789', is_active: true, version: 1, created_at: TS('2026-01-01'), updated_at: TS('2026-01-01') },
    { id: SID.healthfirst, facility_id: FAC, name: 'HealthFirst Distributors',  phone: '+234-803-456-7890', is_active: true, version: 1, created_at: TS('2026-01-01'), updated_at: TS('2026-01-01') },
    { id: SID.biomed,      facility_id: FAC, name: 'BioMed Technologies Ltd',  phone: '+234-804-567-8901', is_active: true, version: 1, created_at: TS('2026-01-01'), updated_at: TS('2026-01-01') },
    { id: SID.surgemed,    facility_id: FAC, name: 'SurgeMed Nigeria',         phone: '+234-805-678-9012', is_active: true, version: 1, created_at: TS('2026-01-01'), updated_at: TS('2026-01-01') },
  ],
  next_cursor: null as string | null,
}

// ─── Stock ────────────────────────────────────────────────────────────────────
// Denormalized: each row includes item metadata (matches backend StockRow shape).
// below reorder: paracetamol(380/500), artesunate(45/100), gloves(120/500), malariaRdt(80/150), pulseOx(2/5)
// near expiry (<30d from 2026-11-30): amoxicillin(Dec-08), gauze(Dec-15), ceftriaxone(Dec-20), oxytocin(Dec-25)
export const DEMO_STOCK = {
  data: [
    { item_id: IID.paracetamol,    name: 'Paracetamol 500mg',          category: 'drug',       base_unit: 'tabs',     is_active: true, on_hand: 380,  reorder_level: 500,  below_reorder: true,  value_kobo: 3_040_000,   earliest_expiry: '2027-03-15' },
    { item_id: IID.amoxicillin,    name: 'Amoxicillin 250mg',          category: 'drug',       base_unit: 'caps',     is_active: true, on_hand: 580,  reorder_level: 300,  below_reorder: false, value_kobo: 8_700_000,   earliest_expiry: '2026-12-08' },
    { item_id: IID.metronidazole,  name: 'Metronidazole 400mg',        category: 'drug',       base_unit: 'tabs',     is_active: true, on_hand: 320,  reorder_level: 200,  below_reorder: false, value_kobo: 3_840_000,   earliest_expiry: '2027-06-20' },
    { item_id: IID.artesunate,     name: 'Artesunate 60mg Injection',  category: 'drug',       base_unit: 'vials',    is_active: true, on_hand: 45,   reorder_level: 100,  below_reorder: true,  value_kobo: 11_250_000,  earliest_expiry: '2027-01-10' },
    { item_id: IID.ceftriaxone,    name: 'Ceftriaxone 1g Injection',   category: 'drug',       base_unit: 'vials',    is_active: true, on_hand: 220,  reorder_level: 150,  below_reorder: false, value_kobo: 33_000_000,  earliest_expiry: '2026-12-20' },
    { item_id: IID.diazepam,       name: 'Diazepam 5mg/ml Injection',  category: 'drug',       base_unit: 'ampoules', is_active: true, on_hand: 85,   reorder_level: 50,   below_reorder: false, value_kobo: 25_500_000,  earliest_expiry: '2027-04-30' },
    { item_id: IID.oxytocin,       name: 'Oxytocin 10IU Injection',    category: 'drug',       base_unit: 'ampoules', is_active: true, on_hand: 134,  reorder_level: 100,  below_reorder: false, value_kobo: 26_800_000,  earliest_expiry: '2026-12-25' },
    { item_id: IID.ors,            name: 'Oral Rehydration Salts',     category: 'drug',       base_unit: 'sachets',  is_active: true, on_hand: 820,  reorder_level: 500,  below_reorder: false, value_kobo: 4_100_000,   earliest_expiry: '2028-01-01' },
    { item_id: IID.gloves,         name: 'Surgical Gloves (Sterile)',  category: 'consumable', base_unit: 'pairs',    is_active: true, on_hand: 120,  reorder_level: 500,  below_reorder: true,  value_kobo: 24_000_000,  earliest_expiry: null         },
    { item_id: IID.cannula,        name: 'IV Cannula 20G',             category: 'consumable', base_unit: 'units',    is_active: true, on_hand: 450,  reorder_level: 300,  below_reorder: false, value_kobo: 22_500_000,  earliest_expiry: null         },
    { item_id: IID.syringe,        name: 'Syringe 5ml with Needle',   category: 'consumable', base_unit: 'units',    is_active: true, on_hand: 1680, reorder_level: 1000, below_reorder: false, value_kobo: 8_400_000,   earliest_expiry: null         },
    { item_id: IID.n95mask,        name: 'N95 Face Mask',              category: 'consumable', base_unit: 'units',    is_active: true, on_hand: 620,  reorder_level: 500,  below_reorder: false, value_kobo: 18_600_000,  earliest_expiry: null         },
    { item_id: IID.gauze,          name: 'Gauze Swabs 10x10cm',       category: 'consumable', base_unit: 'units',    is_active: true, on_hand: 310,  reorder_level: 200,  below_reorder: false, value_kobo: 15_500_000,  earliest_expiry: '2026-12-15' },
    { item_id: IID.glucoseStrip,   name: 'Blood Glucose Test Strips', category: 'reagent',    base_unit: 'strips',   is_active: true, on_hand: 380,  reorder_level: 200,  below_reorder: false, value_kobo: 76_000_000,  earliest_expiry: '2027-02-28' },
    { item_id: IID.malariaRdt,     name: 'Malaria RDT Kit',           category: 'reagent',    base_unit: 'kits',     is_active: true, on_hand: 80,   reorder_level: 150,  below_reorder: true,  value_kobo: 24_000_000,  earliest_expiry: '2027-05-15' },
    { item_id: IID.pregnancyStrip, name: 'Pregnancy Test Strip',      category: 'reagent',    base_unit: 'strips',   is_active: true, on_hand: 215,  reorder_level: 100,  below_reorder: false, value_kobo: 10_750_000,  earliest_expiry: '2027-03-20' },
    { item_id: IID.pulseOx,        name: 'Pulse Oximeter',            category: 'equipment',  base_unit: 'units',    is_active: true, on_hand: 2,    reorder_level: 5,    below_reorder: true,  value_kobo: 160_000_000, earliest_expiry: null         },
    { item_id: IID.thermometer,    name: 'Digital Thermometer',       category: 'equipment',  base_unit: 'units',    is_active: true, on_hand: 14,   reorder_level: 10,   below_reorder: false, value_kobo: 42_000_000,  earliest_expiry: null         },
    { item_id: IID.nebulizerMask,  name: 'Adult Nebulizer Mask',      category: 'equipment',  base_unit: 'units',    is_active: true, on_hand: 28,   reorder_level: 20,   below_reorder: false, value_kobo: 14_000_000,  earliest_expiry: null         },
    { item_id: IID.bpCuff,         name: 'Adult BP Cuff',             category: 'equipment',  base_unit: 'units',    is_active: true, on_hand: 12,   reorder_level: 10,   below_reorder: false, value_kobo: 36_000_000,  earliest_expiry: null         },
  ],
  next_cursor: null as string | null,
}

// ─── Events (sorted newest first) ────────────────────────────────────────────
const EV = {
  facility_id: FAC, batch_id: null as string | null, to_department_id: null as string | null,
  waste_reason: null as string | null, reverses_event_id: null as string | null,
  group_id: null as string | null, note: null as string | null,
  recorded_at: TS('2026-11-30'), user_id: 'user-demo', source: 'web',
  client_device_id: null as string | null, status: 'ACCEPTED' as const,
  reject_reason: null as string | null, warnings: [] as string[],
  clock_skew: false, waste_value_kobo: null as number | null,
}

export const DEMO_EVENTS = {
  data: [
    { ...EV, id: 'ev-d001', type: 'USAGE'        as const, item_id: IID.paracetamol,   quantity: 120, delta_sign: -1, department_id: DID.opd,         occurred_at: TS('2026-11-29') },
    { ...EV, id: 'ev-d002', type: 'USAGE'        as const, item_id: IID.amoxicillin,   quantity: 60,  delta_sign: -1, department_id: DID.paediatrics,  occurred_at: TS('2026-11-29') },
    { ...EV, id: 'ev-d003', type: 'STOCK_IN'     as const, item_id: IID.paracetamol,   quantity: 500, delta_sign:  1, department_id: DID.pharmacy,     occurred_at: TS('2026-11-28'), note: 'Monthly restocking' },
    { ...EV, id: 'ev-d004', type: 'USAGE'        as const, item_id: IID.ceftriaxone,   quantity: 30,  delta_sign: -1, department_id: DID.icu,          occurred_at: TS('2026-11-28') },
    { ...EV, id: 'ev-d005', type: 'USAGE'        as const, item_id: IID.syringe,       quantity: 200, delta_sign: -1, department_id: DID.surgery,      occurred_at: TS('2026-11-27') },
    { ...EV, id: 'ev-d006', type: 'USAGE'        as const, item_id: IID.cannula,       quantity: 50,  delta_sign: -1, department_id: DID.icu,          occurred_at: TS('2026-11-26') },
    { ...EV, id: 'ev-d007', type: 'STOCK_IN'     as const, item_id: IID.gloves,        quantity: 200, delta_sign:  1, department_id: DID.pharmacy,     occurred_at: TS('2026-11-25'), note: 'Urgent restock' },
    { ...EV, id: 'ev-d008', type: 'USAGE'        as const, item_id: IID.glucoseStrip,  quantity: 50,  delta_sign: -1, department_id: DID.lab,          occurred_at: TS('2026-11-25') },
    { ...EV, id: 'ev-d009', type: 'USAGE'        as const, item_id: IID.oxytocin,      quantity: 24,  delta_sign: -1, department_id: DID.maternity,    occurred_at: TS('2026-11-24') },
    { ...EV, id: 'ev-d010', type: 'WASTE'        as const, item_id: IID.metronidazole, quantity: 50,  delta_sign: -1, department_id: DID.pharmacy,     occurred_at: TS('2026-11-23'), waste_reason: 'EXPIRED',             waste_value_kobo: 500_000 },
    { ...EV, id: 'ev-d011', type: 'WASTE'        as const, item_id: IID.n95mask,       quantity: 30,  delta_sign: -1, department_id: DID.emergency,    occurred_at: TS('2026-11-22'), waste_reason: 'DAMAGED',             waste_value_kobo: 450_000 },
    { ...EV, id: 'ev-d012', type: 'REVERSAL'     as const, item_id: IID.n95mask,       quantity: 30,  delta_sign:  1, department_id: DID.emergency,    occurred_at: TS('2026-11-22'), reverses_event_id: 'ev-d011', note: 'Entry error — not actually damaged' },
    { ...EV, id: 'ev-d013', type: 'COUNT_ADJUST' as const, item_id: IID.ors,           quantity: 50,  delta_sign:  1, department_id: DID.pharmacy,     occurred_at: TS('2026-11-19'), note: 'Physical count corrected' },
    { ...EV, id: 'ev-d014', type: 'COUNT_ADJUST' as const, item_id: IID.pulseOx,       quantity: 1,   delta_sign: -1, department_id: DID.icu,          occurred_at: TS('2026-11-18'), note: 'Missing unit — could not locate' },
    { ...EV, id: 'ev-d015', type: 'TRANSFER'     as const, item_id: IID.syringe,       quantity: 100, delta_sign: -1, department_id: DID.pharmacy,     occurred_at: TS('2026-11-17'), to_department_id: DID.emergency },
    { ...EV, id: 'ev-d016', type: 'TRANSFER'     as const, item_id: IID.artesunate,    quantity: 20,  delta_sign: -1, department_id: DID.pharmacy,     occurred_at: TS('2026-11-15'), to_department_id: DID.icu },
    { ...EV, id: 'ev-d017', type: 'USAGE'        as const, item_id: IID.diazepam,      quantity: 15,  delta_sign: -1, department_id: DID.surgery,      occurred_at: TS('2026-11-14') },
    { ...EV, id: 'ev-d018', type: 'USAGE'        as const, item_id: IID.gauze,         quantity: 90,  delta_sign: -1, department_id: DID.surgery,      occurred_at: TS('2026-11-13') },
    { ...EV, id: 'ev-d019', type: 'STOCK_IN'     as const, item_id: IID.pregnancyStrip,quantity: 100, delta_sign:  1, department_id: DID.pharmacy,     occurred_at: TS('2026-11-10'), note: 'BioMed batch delivery' },
    { ...EV, id: 'ev-d020', type: 'STOCK_IN'     as const, item_id: IID.glucoseStrip,  quantity: 200, delta_sign:  1, department_id: DID.pharmacy,     occurred_at: TS('2026-11-08') },
    { ...EV, id: 'ev-d021', type: 'WASTE'        as const, item_id: IID.paracetamol,   quantity: 20,  delta_sign: -1, department_id: DID.pharmacy,     occurred_at: TS('2026-11-05'), waste_reason: 'OVERSTOCK_DISPOSAL', waste_value_kobo: 160_000 },
    { ...EV, id: 'ev-d022', type: 'WASTE'        as const, item_id: IID.oxytocin,      quantity: 10,  delta_sign: -1, department_id: DID.maternity,    occurred_at: TS('2026-11-03'), waste_reason: 'EXPIRED',             waste_value_kobo: 1_000_000 },
    { ...EV, id: 'ev-d023', type: 'USAGE'        as const, item_id: IID.thermometer,   quantity: 2,   delta_sign: -1, department_id: DID.paediatrics,  occurred_at: TS('2026-10-31') },
    { ...EV, id: 'ev-d024', type: 'WASTE'        as const, item_id: IID.malariaRdt,    quantity: 20,  delta_sign: -1, department_id: DID.lab,          occurred_at: TS('2026-10-28'), waste_reason: 'SPOILED',             waste_value_kobo: 300_000 },
    { ...EV, id: 'ev-d025', type: 'STOCK_IN'     as const, item_id: IID.ceftriaxone,   quantity: 100, delta_sign:  1, department_id: DID.pharmacy,     occurred_at: TS('2026-10-25'), note: 'Monthly restocking' },
  ],
  next_cursor: null as string | null,
}

// ─── Alerts ───────────────────────────────────────────────────────────────────
export const DEMO_ALERTS = {
  data: [
    { id: 'alrt-d001', type: 'LOW_STOCK'   as const, item_id: IID.paracetamol, connection_id: null, message: 'Paracetamol 500mg is below reorder level (380 / 500 tabs remaining)',    is_read: false, created_at: TS('2026-11-30'), updated_at: TS('2026-11-30') },
    { id: 'alrt-d002', type: 'LOW_STOCK'   as const, item_id: IID.artesunate,  connection_id: null, message: 'Artesunate 60mg Injection is critically low (45 / 100 vials remaining)', is_read: false, created_at: TS('2026-11-30'), updated_at: TS('2026-11-30') },
    { id: 'alrt-d003', type: 'NEAR_EXPIRY' as const, item_id: IID.amoxicillin, connection_id: null, message: 'Amoxicillin 250mg caps expires in 8 days — 580 caps affected',           is_read: false, created_at: TS('2026-11-29'), updated_at: TS('2026-11-29') },
    { id: 'alrt-d004', type: 'WASTE_SPIKE' as const, item_id: null,            connection_id: null, message: 'Waste rate increased 20% this month vs. the previous month',             is_read: false, created_at: TS('2026-11-28'), updated_at: TS('2026-11-28') },
    { id: 'alrt-d005', type: 'LOW_STOCK'   as const, item_id: IID.pulseOx,     connection_id: null, message: 'Pulse Oximeter stock is critically low (2 / 5 units remaining)',         is_read: false, created_at: TS('2026-11-27'), updated_at: TS('2026-11-27') },
  ],
  next_cursor: null as string | null,
}

// ─── Sync pull snapshot ───────────────────────────────────────────────────────
export const DEMO_PULL = {
  items:            DEMO_ITEMS.data,
  departments:      DEMO_DEPARTMENTS.data,
  suppliers:        DEMO_SUPPLIERS.data,
  batches:          [] as unknown[],
  stock_events:     DEMO_EVENTS.data,
  stock_snapshot:   DEMO_STOCK.data,
  batch_snapshot:   null as null,
  recommendations:  null as null,
  cursor:           'demo-cursor-001',
  next_cursor:      null as string | null,
}

// ─── Import job fixtures ──────────────────────────────────────────────────────
export const DEMO_UPLOAD = {
  id: 'job-demo-001',
  file_name: 'inventory_import.xlsx',
  file_type: 'xlsx',
  sheet_name: 'Sheet1',
  status: 'PENDING_MAPPING',
  columns: ['Item Name', 'Category', 'Unit', 'Quantity', 'Expiry Date', 'Supplier'],
  column_mapping: {} as Record<string, string>,
  rows_total: 0, rows_imported: 0, rows_rejected: 0, rows_duplicate: 0, rows_warned: 0,
  errors: [] as unknown[], warnings: [] as unknown[],
  created_at: TS('2026-11-30'), completed_at: null as string | null,
  sample_rows: [
    ['Paracetamol 500mg', 'drug',       'tabs',  '1000', '2027-06-30', 'PharmaCare Nigeria'],
    ['Amoxicillin 250mg', 'drug',       'caps',  '500',  '2027-03-15', 'Medex Supplies'],
    ['Surgical Gloves L', 'consumable', 'pairs', '200',  '',           'SurgeMed Nigeria'],
  ] as unknown[][],
  suggested_mapping: {
    'Item Name':   'name',
    'Category':    'category',
    'Unit':        'base_unit',
    'Quantity':    'quantity',
    'Expiry Date': 'expiry_date',
    'Supplier':    'supplier_name',
  } as Record<string, string>,
}

export const DEMO_PREVIEW = {
  id: 'job-demo-001',
  status: 'PREVIEWED',
  totals: { total: 24, accepted: 20, rejected: 2, duplicate: 1, warned: 1 },
  rows: [
    { row: 1, status: 'ACCEPTED', code: null, message: null,                           warnings: [],                        values: { name: 'Paracetamol 500mg', category: 'drug',       base_unit: 'tabs',  quantity: 1000 } },
    { row: 2, status: 'ACCEPTED', code: null, message: null,                           warnings: [],                        values: { name: 'Amoxicillin 250mg', category: 'drug',       base_unit: 'caps',  quantity: 500  } },
    { row: 3, status: 'WARNED',   code: 'MISSING_EXPIRY', message: 'No expiry date',  warnings: ['Missing expiry date'],   values: { name: 'Surgical Gloves L', category: 'consumable', base_unit: 'pairs', quantity: 200  } },
    { row: 4, status: 'REJECTED', code: 'UNKNOWN_CATEGORY', message: 'Unknown: "medicine"', warnings: [],                  values: { name: 'Some Drug',         category: 'medicine',   base_unit: 'tabs',  quantity: 50   } },
  ],
  will_create: {} as Record<string, unknown[]>,
}

export const DEMO_IMPORT_DONE = {
  id: 'job-demo-001',
  file_name: 'inventory_import.xlsx',
  file_type: 'xlsx',
  sheet_name: 'Sheet1',
  status: 'COMPLETED',
  columns: ['Item Name', 'Category', 'Unit', 'Quantity', 'Expiry Date', 'Supplier'],
  column_mapping: { 'Item Name': 'name', 'Category': 'category', 'Unit': 'base_unit', 'Quantity': 'quantity' } as Record<string, string>,
  rows_total: 24, rows_imported: 20, rows_rejected: 2, rows_duplicate: 1, rows_warned: 1,
  errors: [] as unknown[], warnings: [] as unknown[],
  created_at: TS('2026-11-30'), completed_at: TS('2026-11-30'),
}
