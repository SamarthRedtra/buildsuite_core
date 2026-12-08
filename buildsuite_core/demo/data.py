# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""Demo dataset: a mid-size Qatar building contractor.

Every company and person here is invented. Rates are plausible 2026 Qatar market rates in
QAR. Dates in the builders are relative to the day the demo is loaded.
"""

COMPANY = "Al Wakra Building Contracting WLL"
ABBR = "AWBC"
FY_START = "2026-01-01"
FY_END = "2026-12-31"
EMAIL_DOMAIN = "awbc.demo"
PASSWORD = "Awbc-Demo-2026!"

# key -> (first, last, persona)
USERS = {
	"director": ("Hamad", "Al-Marri", "Director / Owner"),
	"pm": ("Rashid", "Haddad", "Project Manager"),
	"pm2": ("Anil", "Menon", "Project Manager"),
	"estimator": ("Farah", "Nassar", "Estimator"),
	"qs": ("Joseph", "Mathew", "Quantity Surveyor"),
	"site": ("Omar", "Khalil", "Site Engineer"),
	"site2": ("Bilal", "Qureshi", "Site Engineer"),
	"foreman": ("Ramesh", "Thapa", "Foreman / Supervisor"),
	"procurement": ("Sana", "Iqbal", "Procurement Officer"),
	"store": ("Manoj", "Kumar", "Store Keeper"),
	"accountant": ("Lina", "Saeed", "Accountant"),
	"hr": ("Maryam", "Al-Kuwari", "HR Manager"),
	"admin": ("Karim", "Fawzi", "BuildSuite Administrator"),
}


def email(key):
	return f"{USERS[key][0].lower()}@{EMAIL_DOMAIN}"


INVOICE_TERMS = [
	(
		"Progress Billing (Qatar)",
		"1. Basis: This invoice is raised for work certified by the Engineer for the period stated, as per the contract payment schedule.\n"
		"2. Retention: Retention is withheld at the contract rate and released per the contract (50% on handover, 50% after the defects liability period).\n"
		"3. Advance recovery: Advance payment is recovered pro-rata from each certified payment.\n"
		"4. Payment: Due within the credit period stated on this invoice, by bank transfer quoting this invoice number.\n"
		"5. Disputes: Any discrepancy must be notified in writing within 7 days; undisputed amounts shall not be withheld.",
	),
	(
		"Standard Invoice (Qatar)",
		"1. Payment is due by the date stated on this invoice, by bank transfer to the account communicated separately.\n"
		"2. All amounts are in Qatari Riyals (QAR).\n"
		"3. Any discrepancy must be notified in writing within 7 days of receipt.",
	),
]

# --- Rate Master: 35 materials, 9 labour, 5 equipment ------------------------------------
# code -> (description, category, rate_master_category, uom, rate QAR, previous rate or None)
RATES = {
	"MAT-CEM-OPC": ("OPC cement 42.5N (50 kg bag)", "Material", "Cement", "Bag", 16.0, 15.5),
	"MAT-CEM-SRC": ("Sulphate-resisting cement (50 kg bag)", "Material", "Cement", "Bag", 19.0, None),
	"MAT-RMC-C20": ("Ready-mix concrete C20 blinding", "Material", "Cement", "Cubic Meter", 215.0, None),
	"MAT-RMC-C30": ("Ready-mix concrete C30/37", "Material", "Cement", "Cubic Meter", 255.0, 248.0),
	"MAT-RMC-C40": ("Ready-mix concrete C40/50 SRC", "Material", "Cement", "Cubic Meter", 290.0, 282.0),
	"MAT-SAND-WSH": ("Washed sand", "Material", "Aggregate", "Cubic Meter", 70.0, None),
	"MAT-AGG-10": ("Gabbro aggregate 10 mm", "Material", "Aggregate", "Cubic Meter", 100.0, None),
	"MAT-AGG-20": ("Gabbro aggregate 20 mm", "Material", "Aggregate", "Cubic Meter", 95.0, 92.0),
	"MAT-REBAR-T12": ("Rebar T12 B500B", "Material", "Steel", "Tonne", 2650.0, 2720.0),
	"MAT-REBAR-T16": ("Rebar T16 B500B", "Material", "Steel", "Tonne", 2600.0, 2680.0),
	"MAT-REBAR-T20": ("Rebar T20 B500B", "Material", "Steel", "Tonne", 2580.0, 2650.0),
	"MAT-BW-ANN": ("Annealed binding wire", "Material", "Steel", "Kg", 6.5, None),
	"MAT-BLK-200": ("Hollow concrete block 200 mm", "Material", "Masonry", "Nos", 3.2, 3.0),
	"MAT-BLK-150": ("Hollow concrete block 150 mm", "Material", "Masonry", "Nos", 2.7, None),
	"MAT-BLK-100": ("Solid concrete block 100 mm", "Material", "Masonry", "Nos", 2.4, None),
	"MAT-PLY-18": ("Film-faced formwork plywood 18 mm", "Material", "Formwork", "Nos", 85.0, None),
	"MAT-TMB-2X4": ("Formwork timber 2x4", "Material", "Formwork", "Meter", 6.5, None),
	"MAT-WPM-BIT": ("Bituminous membrane 4 mm", "Material", "Waterproofing", "Square Meter", 28.0, None),
	"MAT-WPM-CEM": ("Cementitious waterproofing coating", "Material", "Waterproofing", "Kg", 9.0, None),
	"MAT-PRM-BIT": ("Bitumen primer", "Material", "Waterproofing", "Litre", 9.0, None),
	"MAT-PLS-CEM": ("Cement plaster premix (40 kg bag)", "Material", "Finishes", "Bag", 22.0, None),
	"MAT-TIL-POR": ("Porcelain floor tile 60x60", "Material", "Finishes", "Square Meter", 55.0, 58.0),
	"MAT-TIL-ADH": ("Tile adhesive (25 kg bag)", "Material", "Finishes", "Bag", 32.0, None),
	"MAT-TIL-GRT": ("Tile grout", "Material", "Finishes", "Kg", 6.0, None),
	"MAT-PNT-EMU": ("Interior emulsion paint", "Material", "Finishes", "Litre", 12.0, None),
	"MAT-PNT-PRM": ("Sealer primer", "Material", "Finishes", "Litre", 9.0, None),
	"MAT-GYP-12": ("Gypsum board 12.5 mm", "Material", "Finishes", "Square Meter", 18.0, None),
	"MAT-INS-XPS": ("XPS insulation board 50 mm", "Material", "Consumable", "Square Meter", 32.0, None),
	"MAT-DPM-POLY": ("Polyethylene DPM 1000 gauge", "Material", "Consumable", "Square Meter", 2.5, None),
	"MAT-PIPE-UPVC110": ("uPVC drainage pipe 110 mm", "Material", "MEP", "Meter", 24.0, None),
	"MAT-PIPE-PPR25": ("PPR water pipe 25 mm", "Material", "MEP", "Meter", 7.0, None),
	"MAT-CBL-4C16": ("Cable 4C x 16 mm2 XLPE", "Material", "MEP", "Meter", 48.0, 45.0),
	"MAT-CBL-3C2.5": ("Cable 3C x 2.5 mm2", "Material", "MEP", "Meter", 6.5, None),
	"MAT-DUCT-GI": ("GI ductwork (fabricated)", "Material", "MEP", "Square Meter", 95.0, None),
	"MAT-PAV-80": ("Interlock paver 80 mm", "Material", "Masonry", "Square Meter", 45.0, None),
	"LAB-FOREMAN": ("Foreman", "Labour", "Skilled Labour", "Day", 320.0, None),
	"LAB-MASON": ("Mason", "Labour", "Skilled Labour", "Day", 180.0, 170.0),
	"LAB-STEEL": ("Steel fixer", "Labour", "Skilled Labour", "Day", 175.0, None),
	"LAB-CARP": ("Shuttering carpenter", "Labour", "Skilled Labour", "Day", 175.0, None),
	"LAB-ELEC": ("Electrician", "Labour", "Skilled Labour", "Day", 220.0, None),
	"LAB-PLMB": ("Plumber", "Labour", "Skilled Labour", "Day", 210.0, None),
	"LAB-TILE": ("Tile fixer", "Labour", "Semi-skilled Labour", "Day", 185.0, None),
	"LAB-PNTR": ("Painter", "Labour", "Semi-skilled Labour", "Day", 160.0, None),
	"LAB-HELP": ("General helper", "Labour", "Unskilled Labour", "Day", 110.0, 105.0),
	"EQ-TCRANE": ("Tower crane, operated (hire)", "Equipment", "Plant", "Day", 2800.0, None),
	"EQ-EXC20": ("Excavator 20 t with operator", "Equipment", "Plant", "Day", 1600.0, None),
	"EQ-PUMP": ("Concrete boom pump", "Equipment", "Plant", "Hour", 450.0, None),
	"EQ-VIB": ("Poker vibrator", "Equipment", "Plant", "Day", 60.0, None),
	"EQ-SCAF": ("Scaffolding set (100 m2)", "Equipment", "Plant", "Day", 140.0, None),
}
EXTRA_RATE_CATEGORIES = [("MEP", "Material"), ("Waterproofing", "Material")]

# code -> (name, category, uom, [(rate code, coefficient)])
ASSEMBLIES = {
	"ASM-C30-SLAB": (
		"RC slab concrete C30/37, placed and vibrated",
		"Concrete",
		"Cubic Meter",
		[("MAT-RMC-C30", 1.03), ("LAB-MASON", 0.15), ("LAB-HELP", 0.5), ("EQ-PUMP", 0.08), ("EQ-VIB", 0.05)],
	),
	"ASM-REBAR-T16": (
		"Reinforcement T16, cut, bent and fixed",
		"Reinforcement",
		"Tonne",
		[("MAT-REBAR-T16", 1.05), ("MAT-BW-ANN", 8), ("LAB-STEEL", 2.2), ("LAB-HELP", 1.5)],
	),
	"ASM-FORM-SLAB": (
		"Formwork to slabs and beams",
		"General",
		"Square Meter",
		[("MAT-PLY-18", 0.12), ("MAT-TMB-2X4", 1.5), ("LAB-CARP", 0.18), ("LAB-HELP", 0.12)],
	),
	"ASM-BLK-200": (
		"200 mm hollow blockwork in cement mortar",
		"Masonry",
		"Square Meter",
		[
			("MAT-BLK-200", 12.5),
			("MAT-CEM-OPC", 0.25),
			("MAT-SAND-WSH", 0.02),
			("LAB-MASON", 0.12),
			("LAB-HELP", 0.12),
		],
	),
	"ASM-PLASTER-15": (
		"Internal cement plaster 15 mm",
		"General",
		"Square Meter",
		[("MAT-PLS-CEM", 0.6), ("LAB-MASON", 0.08), ("LAB-HELP", 0.06)],
	),
	"ASM-WPM-FDN": (
		"Bituminous waterproofing to foundations",
		"General",
		"Square Meter",
		[("MAT-PRM-BIT", 0.3), ("MAT-WPM-BIT", 1.15), ("LAB-MASON", 0.04), ("LAB-HELP", 0.05)],
	),
}

# code -> (name, [(group, line_type, assembly_or_rate, description, qty, uom, cost_head)])
TEMPLATES = {
	"TPL-RES-TOWER": (
		"Residential tower: shell and core",
		[
			(
				"Substructure",
				"Assembly",
				"ASM-WPM-FDN",
				"Waterproofing to raft and walls",
				2400,
				"Square Meter",
				"Material",
			),
			(
				"Substructure",
				"Assembly",
				"ASM-C30-SLAB",
				"Raft foundation concrete",
				1800,
				"Cubic Meter",
				"Material",
			),
			("Substructure", "Assembly", "ASM-REBAR-T16", "Raft reinforcement", 210, "Tonne", "Material"),
			(
				"Superstructure",
				"Assembly",
				"ASM-C30-SLAB",
				"Columns, cores and slabs",
				6400,
				"Cubic Meter",
				"Material",
			),
			("Superstructure", "Assembly", "ASM-REBAR-T16", "Frame reinforcement", 820, "Tonne", "Material"),
			(
				"Superstructure",
				"Assembly",
				"ASM-FORM-SLAB",
				"Formwork to slabs and beams",
				30500,
				"Square Meter",
				"Material",
			),
			(
				"Finishes",
				"Assembly",
				"ASM-BLK-200",
				"Blockwork partitions",
				21000,
				"Square Meter",
				"Material",
			),
			("Finishes", "Assembly", "ASM-PLASTER-15", "Internal plaster", 38000, "Square Meter", "Material"),
		],
	),
	"TPL-VILLA-G1": (
		"Villa G+1: structure and finishes",
		[
			(
				"Substructure",
				"Assembly",
				"ASM-WPM-FDN",
				"Waterproofing to footings",
				180,
				"Square Meter",
				"Material",
			),
			(
				"Substructure",
				"Assembly",
				"ASM-C30-SLAB",
				"Footings and ground beams",
				95,
				"Cubic Meter",
				"Material",
			),
			(
				"Superstructure",
				"Assembly",
				"ASM-C30-SLAB",
				"Columns and slabs",
				140,
				"Cubic Meter",
				"Material",
			),
			("Superstructure", "Assembly", "ASM-REBAR-T16", "Reinforcement", 24, "Tonne", "Material"),
			(
				"Finishes",
				"Assembly",
				"ASM-BLK-200",
				"External and internal blockwork",
				900,
				"Square Meter",
				"Material",
			),
			("Finishes", "Resource", "LAB-PNTR", "Painting crew allowance", 60, "Day", "Labour"),
		],
	),
}

CUSTOMERS = [
	("Pearl Crescent Developments WLL", "Company"),
	("Al Wakra Garden Homes Real Estate", "Company"),
	("Harbour View Holdings WLL", "Company"),
	("Northbay Education Services WLL", "Company"),
]

# name -> (supplier_group, trade or None)
SUPPLIERS = {
	"Bayside Readymix Concrete WLL": ("Raw Material", None),
	"Gulf Rebar Trading WLL": ("Raw Material", None),
	"Mesaieed Blocks & Interlock Factory": ("Raw Material", None),
	"Al Sadd Building Materials Trading": ("Raw Material", None),
	"Corniche Electrical Supplies WLL": ("Hardware", None),
	"Falcon Hardware & Tools Trading": ("Hardware", None),
	"Rayyan Plant Hire WLL": ("Services", None),
}
# name -> trade (a seeded Construction Trade)
SUBCONTRACTORS = {
	"Orbit MEP Contracting WLL": "Electrical",
	"Shield Waterproofing Services WLL": "Waterproofing",
	"Finecoat Interiors & Finishes WLL": "Painting",
}

# Stock items bought and consumed on site: code -> (name, uom, rate code, supplier)
ITEMS = {
	"CEM-OPC-50": ("OPC cement 42.5N 50 kg", "Bag", "MAT-CEM-OPC", "Al Sadd Building Materials Trading"),
	"RMC-C30": ("Ready-mix concrete C30/37", "Cubic Meter", "MAT-RMC-C30", "Bayside Readymix Concrete WLL"),
	"RMC-C40": (
		"Ready-mix concrete C40/50 SRC",
		"Cubic Meter",
		"MAT-RMC-C40",
		"Bayside Readymix Concrete WLL",
	),
	"REBAR-T16": ("Rebar T16 B500B", "Tonne", "MAT-REBAR-T16", "Gulf Rebar Trading WLL"),
	"REBAR-T12": ("Rebar T12 B500B", "Tonne", "MAT-REBAR-T12", "Gulf Rebar Trading WLL"),
	"BLK-200": ("Hollow concrete block 200 mm", "Nos", "MAT-BLK-200", "Mesaieed Blocks & Interlock Factory"),
	"SAND-WSH": ("Washed sand", "Cubic Meter", "MAT-SAND-WSH", "Al Sadd Building Materials Trading"),
	"PLY-18": ("Formwork plywood 18 mm", "Nos", "MAT-PLY-18", "Falcon Hardware & Tools Trading"),
	"BW-ANN": ("Annealed binding wire", "Kg", "MAT-BW-ANN", "Gulf Rebar Trading WLL"),
	"CBL-4C16": ("Cable 4C x 16 mm2 XLPE", "Meter", "MAT-CBL-4C16", "Corniche Electrical Supplies WLL"),
	"TIL-POR-6060": (
		"Porcelain floor tile 60x60",
		"Square Meter",
		"MAT-TIL-POR",
		"Al Sadd Building Materials Trading",
	),
}

# Projects: key -> spec. start_offset = days before today the project started.
PROJECTS = {
	"tower": {
		"id": "AWBC-P2601",
		"name": "Lusail Marina Residences Tower (G+18)",
		"customer": "Pearl Crescent Developments WLL",
		"category": "Residential",
		"location": "Lusail Marina District, Lusail",
		"pm": "pm",
		"team": ["director", "estimator", "qs", "site", "foreman", "procurement", "store", "accountant"],
		"start_offset": 210,
		"duration": 540,
		"progress": 0.55,
		"contract_value": 48500000,
		"status": "Ongoing",
	},
	"villas": {
		"id": "AWBC-P2602",
		"name": "Al Wakra Garden Villas (24 units)",
		"customer": "Al Wakra Garden Homes Real Estate",
		"category": "Residential",
		"location": "Al Wakra South, Al Wakra",
		"pm": "pm2",
		"team": ["director", "estimator", "qs", "site2", "foreman", "procurement", "store", "accountant"],
		"start_offset": 120,
		"duration": 420,
		"progress": 0.30,
		"contract_value": 21800000,
		"status": "Ongoing",
	},
	"fitout": {
		"id": "AWBC-P2603",
		"name": "Harbour View Office Fit-out, Level 5",
		"customer": "Harbour View Holdings WLL",
		"category": "Interior",
		"location": "West Bay, Doha",
		"pm": "pm",
		"team": ["director", "qs", "site2", "accountant"],
		"start_offset": 160,
		"duration": 130,
		"progress": 1.0,
		"contract_value": 3650000,
		"status": "Completed",
	},
	"school": {
		"id": "AWBC-P2604",
		"name": "Northbay School Extension, Block B",
		"customer": "Northbay Education Services WLL",
		"category": "Commercial",
		"location": "Al Khor",
		"pm": "pm2",
		"team": ["director", "estimator", "qs"],
		"start_offset": -30,
		"duration": 360,
		"progress": 0.0,
		"contract_value": 9200000,
		"status": "New",
	},
}

# Field workforce: (first, last, labour trade, daily wage QAR, OT hourly QAR)
WORKERS = [
	("Ram", "Bahadur", "Mason", 70, 11),
	("Sunil", "Rai", "Mason", 70, 11),
	("Dil", "Gurung", "Mason", 68, 10),
	("Arjun", "Tamang", "Mason", 68, 10),
	("Mohammed", "Rafiq", "Steel Fixer", 72, 11),
	("Abdul", "Karim", "Steel Fixer", 72, 11),
	("Rafiqul", "Islam", "Steel Fixer", 70, 11),
	("Sanjay", "Yadav", "Carpenter", 72, 11),
	("Vinod", "Kumar", "Carpenter", 70, 11),
	("Prakash", "Shrestha", "Carpenter", 70, 11),
	("Joseph", "Antony", "Electrician", 85, 13),
	("Rajesh", "Pillai", "Electrician", 85, 13),
	("Imran", "Ali", "Plumber", 80, 12),
	("Shahid", "Hussain", "Plumber", 80, 12),
	("Kiran", "Lama", "Tile Fixer", 75, 11),
	("Bikash", "Magar", "Tile Fixer", 75, 11),
	("Anwar", "Hossain", "Painter", 65, 10),
	("Sujan", "Thapa", "Painter", 65, 10),
	("Hari", "Karki", "Helper", 45, 7),
	("Gopal", "Bista", "Helper", 45, 7),
	("Nabin", "Adhikari", "Helper", 45, 7),
	("Raju", "Mondal", "Helper", 45, 7),
	("Salim", "Sheikh", "Helper", 45, 7),
	("Ravi", "Chaudhary", "Helper", 45, 7),
	("Suresh", "Bhandari", "Helper", 45, 7),
	("Dipak", "Rana", "Helper", 45, 7),
	("Amit", "Das", "Operator", 90, 14),
	("Kamal", "Hassan", "Operator", 90, 14),
	("Tek", "Basnet", "Foreman", 120, 18),
	("Lal", "Bahadur", "Foreman", 120, 18),
]
LABOUR_TRADES = sorted({w[2] for w in WORKERS})

# crew name -> (leader index into WORKERS, trade, member indexes)
CREWS = {
	"Tower Concrete Crew A": (28, "Mason", [0, 1, 2, 3, 18, 19, 20]),
	"Tower Rebar Crew": (4, "Steel Fixer", [4, 5, 6, 21, 22]),
	"Villa Masonry Crew": (29, "Mason", [7, 8, 9, 23, 24, 25]),
	"MEP Support Crew": (10, "Electrician", [10, 11, 12, 13]),
}

# name -> (machinery type, ownership, owner/vendor, rate, unit)
MACHINES = {
	"TC-01 Tower Crane Liebherr 150 EC-B": ("Tower Crane", "Hired", "Rayyan Plant Hire WLL", 2800, "Days"),
	"EX-02 Excavator CAT 320": ("Excavator", "Owned", None, 1600, "Days"),
	"BP-03 Concrete Boom Pump 36 m": ("Concrete Pump", "Hired", "Rayyan Plant Hire WLL", 450, "Hours"),
	"TM-04 Transit Mixer 9 m3": ("Transit Mixer", "Owned", None, 950, "Days"),
	"FL-05 Telehandler JCB 540-170": ("Telehandler", "Owned", None, 850, "Days"),
	"DG-06 Diesel Generator 250 kVA": ("Generator", "Owned", None, 380, "Days"),
	"RL-07 Vibratory Roller 10 t": ("Roller", "Hired", "Rayyan Plant Hire WLL", 1100, "Days"),
	"WP-08 Dewatering Pump 4 in": ("Pump", "Owned", None, 120, "Days"),
}
