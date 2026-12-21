"""Definitions of every data form in the project database.

T01..T12 are GDRPL's 12 reconnaissance forms ("Forms For inception report.xlsx"), with the
same columns and legend codes. The rest hold the other inputs of the Inception Report.
The Data desk screen, the Excel import/export and the checks all read this one file, so
adding a column here adds it everywhere.

Column types: text, long (multi-line text), number, km (a chainage: 12.500 or 12+500),
code (one of `codes`), date, int.
chainage: "range" (ch_from/ch_to), "point" (ch) or None.
coverage: the checks require the rows to cover the whole project length:
          "full" once, "per_side" once for LHS and once for RHS, "per_direction" for INC and DEC.
"""

LANES = {"SL": "Single lane", "IL": "Intermediate lane", "2L": "Two lane", "4L": "Four lane", "6L": "Six lane"}

FORMS = {
    "SITEVISIT": {
        "title": "Site visit", "group": "Project", "chainage": None,
        "help": "When the reconnaissance visit took place, who went and whom they met.",
        "columns": [
            {"key": "date_from", "label": "From date", "type": "date", "required": True},
            {"key": "date_to", "label": "To date", "type": "date", "required": True},
            {"key": "members", "label": "Team members who visited", "type": "text", "required": True},
            {"key": "officials", "label": "Client officials met", "type": "text"},
            {"key": "notes", "label": "Notes", "type": "long"},
        ],
    },
    "T01": {
        "title": "T1 Existing pavement", "group": "Reconnaissance", "chainage": "range", "coverage": "full",
        "help": "Carriageway type, width and lanes, and shoulders, stretch by stretch.",
        "columns": [
            {"key": "cw_type", "label": "Carriageway type", "type": "code", "codes": {"BT": "Bituminous", "CC": "Cement concrete"}, "required": True},
            {"key": "cw_width", "label": "Carriageway width (m)", "type": "number", "required": True, "min": 2, "max": 40},
            {"key": "lanes", "label": "Lane details", "type": "code", "codes": LANES, "required": True},
            {"key": "sh_type", "label": "Shoulder type", "type": "code", "codes": {"ES": "Earthen", "GS": "Granular", "PSS": "Paved side shoulder", "NIL": "No shoulder"}},
            {"key": "sh_width", "label": "Shoulder width (m)", "type": "number", "min": 0, "max": 5},
            {"key": "remark", "label": "Remark", "type": "text"},
        ],
    },
    "T02": {
        "title": "T2 Land use", "group": "Reconnaissance", "chainage": "range", "coverage": "per_side",
        "help": "Land use on each side. Fill LHS and RHS separately; each must cover the full length.",
        "columns": [
            {"key": "side", "label": "Side", "type": "code", "codes": {"LHS": "Left", "RHS": "Right"}, "required": True},
            {"key": "land_use", "label": "Land use", "type": "code", "required": True,
             "codes": {"R": "Residential", "C": "Commercial", "I": "Industrial", "AG": "Agricultural", "NA": "Non-agricultural", "F": "Forest"}},
            {"key": "remark", "label": "Remark", "type": "text"},
        ],
    },
    "T03": {
        "title": "T3 Pavement condition", "group": "Reconnaissance", "chainage": "range", "coverage": "per_direction",
        "help": "Visual condition every 500 m, for each direction.",
        "columns": [
            {"key": "direction", "label": "Direction", "type": "code", "codes": {"INC": "Increasing", "DEC": "Decreasing"}, "required": True},
            {"key": "condition", "label": "Condition", "type": "code", "codes": {"G": "Good", "F": "Fair", "P": "Poor"}, "required": True},
            {"key": "remark", "label": "Remark", "type": "text"},
        ],
    },
    "T04": {
        "title": "T4 Existing ROW", "group": "Reconnaissance", "chainage": "range", "coverage": "full",
        "help": "Existing right of way width.",
        "columns": [
            {"key": "row_width", "label": "ROW width (m)", "type": "number", "required": True, "min": 3, "max": 200},
            {"key": "remark", "label": "Remark", "type": "text"},
        ],
    },
    "T05": {
        "title": "T5 Terrain", "group": "Reconnaissance", "chainage": "range", "coverage": "full",
        "help": "Average cross slope; terrain is worked out from it (above 25% is mountainous/steep).",
        "columns": [
            {"key": "cross_slope", "label": "Avg. cross slope (%)", "type": "number", "required": True, "min": 0, "max": 100},
            {"key": "terrain", "label": "Terrain", "type": "code", "codes": {"P": "Plain / rolling", "M": "Mountainous / steep"}, "computed": True},
            {"key": "remark", "label": "Remark", "type": "text"},
        ],
    },
    "T06": {
        "title": "T6 Built-up areas", "group": "Reconnaissance", "chainage": "range", "coverage": None,
        "help": "Villages and built-up stretches along the road.",
        "columns": [
            {"key": "name", "label": "Built-up area / village", "type": "text", "required": True},
            {"key": "side", "label": "Side", "type": "code", "codes": {"LHS": "Left", "RHS": "Right", "BOTH": "Both"}},
            {"key": "remark", "label": "Remark", "type": "text"},
        ],
    },
    "T07": {
        "title": "T7 Junctions", "group": "Reconnaissance", "chainage": "point",
        "columns": [
            {"key": "category", "label": "Cross road category", "type": "code", "required": True,
             "codes": {"EW": "Expressway", "NH": "National highway", "SH": "State highway", "MDR": "Major district road", "ODR": "Other district road", "VR": "Village road"}},
            {"key": "jn_type", "label": "Type", "type": "code", "codes": {"+": "Cross (+)", "T": "T", "Y": "Y"}, "required": True},
            {"key": "side", "label": "Side", "type": "code", "codes": {"LHS": "Left", "RHS": "Right", "BOTH": "Both"}, "required": True},
            {"key": "cross_width", "label": "Cross road width (m)", "type": "number", "min": 1, "max": 60},
            {"key": "towards", "label": "Cross road towards", "type": "text"},
            {"key": "remark", "label": "Remark", "type": "text"},
        ],
    },
    "T08": {
        "title": "T8 Utilities", "group": "Reconnaissance", "chainage": "range",
        "columns": [
            {"key": "direction", "label": "Side", "type": "code", "codes": {"LHS": "LHS (increasing)", "RHS": "RHS (decreasing)", "BOTH": "Both"}, "required": True},
            {"key": "utility", "label": "Utility type", "type": "code", "required": True,
             "codes": {"O": "OFC cable", "H": "HT line", "L": "LT line", "G": "Gas line", "W": "Water supply line", "D": "Drainage line", "X": "Other"}},
            {"key": "remark", "label": "Remark / other type", "type": "text"},
        ],
    },
    "T09": {
        "title": "T9 Roadside structures", "group": "Reconnaissance", "chainage": "point",
        "help": "Religious structures (temple, church, mosque, graveyard...) and wayside amenities (fuel station, hospital, bus bay...).",
        "columns": [
            {"key": "side", "label": "Side", "type": "code", "codes": {"LHS": "Left", "RHS": "Right"}, "required": True},
            {"key": "category", "label": "Category", "type": "code", "codes": {"REL": "Religious", "WAY": "Wayside amenity", "PUB": "Public building / school", "OTH": "Other"}, "required": True},
            {"key": "details", "label": "Details", "type": "text", "required": True},
            {"key": "remark", "label": "Remark", "type": "text"},
        ],
    },
    "T10": {
        "title": "T10 CD structures", "group": "Reconnaissance", "chainage": "point",
        "help": "Culverts and bridges. Span arrangement as 'nos x span', e.g. 3 x 6.0.",
        "columns": [
            {"key": "cd_type", "label": "Type", "type": "code", "required": True,
             "codes": {"PC": "Pipe culvert", "BC": "Box culvert", "SB": "Slab culvert", "AC": "Arch culvert", "MNB": "Minor bridge", "MJB": "Major bridge", "CW": "Causeway", "CS": "Canal syphon"}},
            {"key": "spans", "label": "Span arrangement (nos x span m)", "type": "text"},
            {"key": "width", "label": "Out-to-out width (m)", "type": "number", "min": 1, "max": 80},
            {"key": "remark", "label": "Remark", "type": "text"},
        ],
    },
    "T11": {
        "title": "T11 Grade-separated structures", "group": "Reconnaissance", "chainage": "point",
        "columns": [
            {"key": "gs_type", "label": "Type", "type": "code", "required": True,
             "codes": {"FO": "Flyover", "ROB": "Railway over bridge", "RUB": "Railway under bridge", "OP": "Overpass", "VUP": "Vehicular underpass", "LVUP": "Light vehicular underpass", "SVUP": "Small vehicular underpass"}},
            {"key": "spans", "label": "Span arrangement", "type": "text"},
            {"key": "width", "label": "Out-to-out width (m)", "type": "number", "min": 1, "max": 80},
            {"key": "remark", "label": "Remark", "type": "text"},
        ],
    },
    "T12": {
        "title": "T12 Sharp curves", "group": "Reconnaissance", "chainage": "point",
        "columns": [
            {"key": "kind", "label": "Curve", "type": "code", "codes": {"H": "Horizontal", "V": "Vertical"}, "required": True},
            {"key": "speed", "label": "Achieved speed (km/h)", "type": "number", "min": 5, "max": 120},
            {"key": "radius", "label": "Radius (m), if known", "type": "number", "min": 1, "max": 5000},
            {"key": "remark", "label": "Remark", "type": "text"},
        ],
    },
    "TEAM": {
        "title": "Team", "group": "Project", "chainage": None,
        "help": "Key personnel and support staff as in the bid.",
        "columns": [
            {"key": "name", "label": "Name", "type": "text", "required": True},
            {"key": "position", "label": "Position", "type": "text", "required": True},
            {"key": "qualification", "label": "Qualification", "type": "text"},
            {"key": "man_months", "label": "Man-months", "type": "number", "min": 0, "max": 100},
            {"key": "key_staff", "label": "Key personnel", "type": "code", "codes": {"Y": "Yes", "N": "No"}},
            {"key": "at_site", "label": "Deployed at site", "type": "code", "codes": {"Y": "Yes", "N": "No"}},
        ],
    },
    "PROGRAMME": {
        "title": "Work programme", "group": "Project", "chainage": None,
        "help": "Submission schedule. 'Fill from RFP schedule' creates it from the stage due days.",
        "columns": [
            {"key": "stage", "label": "Stage", "type": "text", "required": True},
            {"key": "activity", "label": "Activity / deliverable", "type": "text", "required": True},
            {"key": "copies", "label": "No. of copies", "type": "int", "min": 0, "max": 50},
            {"key": "day", "label": "Days from commencement", "type": "int", "min": 0, "max": 3000},
        ],
    },
    "DEPARTMENTS": {
        "title": "Key departments", "group": "Project", "chainage": None,
        "columns": [
            {"key": "sub_stage", "label": "Sub-stage / document", "type": "text", "required": True},
            {"key": "department", "label": "Reviewing and accepting authority", "type": "text", "required": True},
        ],
    },
    "DEVPLANS": {
        "title": "Development plans", "group": "Area", "chainage": None,
        "help": "Plans of local bodies along the road (TP schemes, master plans, ongoing works).",
        "columns": [
            {"key": "authority", "label": "Authority", "type": "text", "required": True},
            {"key": "plan", "label": "Plan / work", "type": "long", "required": True},
            {"key": "location", "label": "Location / chainage", "type": "text"},
            {"key": "status", "label": "Status", "type": "text"},
            {"key": "impact", "label": "Impact on the project", "type": "long"},
        ],
    },
    "AREA": {
        "title": "Area context", "group": "Area", "chainage": None, "needs_confirmation": True,
        "help": "Geography, economy, population, road network. The agent can draft these; a person must confirm each row before it is used.",
        "columns": [
            {"key": "topic", "label": "Topic", "type": "code", "required": True,
             "codes": {"geography": "Geography", "economy": "Economy", "population": "Population", "road_network": "Road network", "climate": "Climate & rainfall", "soil": "Soil & subsoil", "constraints": "Constraints", "other": "Other"}},
            {"key": "text", "label": "Text", "type": "long", "required": True},
            {"key": "source", "label": "Source", "type": "text", "required": True},
        ],
    },
    "STANDARDS": {
        "title": "Design standards", "group": "Standards", "chainage": None,
        "help": "Optional. Values filled here replace the template's IRC tables in Chapters 6 and 9. Cite the IRC clause.",
        "columns": [
            {"key": "parameter", "label": "Parameter", "type": "text", "required": True},
            {"key": "terrain", "label": "Terrain", "type": "text"},
            {"key": "value", "label": "Value", "type": "text", "required": True},
            {"key": "reference", "label": "IRC reference", "type": "text", "required": True},
        ],
    },
    "EQUIPMENT": {
        "title": "Equipment & lab", "group": "QAP", "chainage": None,
        "help": "Survey instruments and lab used, for the QAP.",
        "columns": [
            {"key": "item", "label": "Item", "type": "text", "required": True},
            {"key": "model", "label": "Make / model", "type": "text"},
            {"key": "purpose", "label": "Used for", "type": "text"},
            {"key": "calibration", "label": "Calibration valid till", "type": "date"},
        ],
    },
}

# ---------------- stage 2 to 8 inputs ----------------
# These feed the Alignment, Feasibility, LA & Clearances I/II, DPR, Technical Schedules, Award and
# Possession reports. Survey and design numbers come from the team's own workings (traffic Excel,
# IRC:37 sheet, cost estimate); the agent never invents them, it only adds them up and writes around them.

SIDE3 = {"LHS": "Left", "RHS": "Right", "BOTH": "Both"}
YN = {"Y": "Yes", "N": "No"}
STRUCT_CODES = {"PC": "Pipe culvert", "BC": "Box culvert", "SB": "Slab culvert", "MNB": "Minor bridge", "MJB": "Major bridge",
                "ROB": "Railway over bridge", "RUB": "Railway under bridge", "FO": "Flyover", "VUP": "Vehicular underpass",
                "LVUP": "Light vehicular underpass", "SVUP": "Small vehicular underpass", "PUP": "Pedestrian underpass",
                "CUP": "Cattle underpass", "FOB": "Foot over bridge"}

FORMS.update({
    "TRAFFIC": {
        "title": "Traffic count stations", "group": "Traffic & pavement", "chainage": "point",
        "help": "One row per classified count station (7-day count). AADT in PCU is worked out as ADT x seasonal factor.",
        "columns": [
            {"key": "station", "label": "Station / homogeneous section", "type": "text", "required": True},
            {"key": "date_from", "label": "Count started", "type": "date"},
            {"key": "days", "label": "Days counted", "type": "int", "min": 1, "max": 14},
            {"key": "adt_veh", "label": "ADT (vehicles/day)", "type": "number", "required": True, "min": 0, "max": 500000},
            {"key": "adt_pcu", "label": "ADT (PCU/day)", "type": "number", "required": True, "min": 0, "max": 900000},
            {"key": "sf", "label": "Seasonal factor", "type": "number", "min": 0.5, "max": 2},
            {"key": "aadt_pcu", "label": "AADT (PCU/day)", "type": "number", "computed": True},
            {"key": "cv_pct", "label": "Commercial vehicles (%)", "type": "number", "min": 0, "max": 100},
            {"key": "remark", "label": "Remark", "type": "text"},
        ],
    },
    "GROWTH": {
        "title": "Traffic growth rates", "group": "Traffic & pavement", "chainage": None,
        "help": "Adopted growth rate for each period (IRC:108 elasticity method or as agreed). The first 'from' year is the base year of the projection.",
        "columns": [
            {"key": "year_from", "label": "From year", "type": "int", "required": True, "min": 2000, "max": 2100},
            {"key": "year_to", "label": "To year", "type": "int", "required": True, "min": 2000, "max": 2100},
            {"key": "rate", "label": "Growth rate (% per year)", "type": "number", "required": True, "min": 0, "max": 20},
            {"key": "basis", "label": "Basis", "type": "text"},
        ],
    },
    "AXLE": {
        "title": "Axle load survey (VDF)", "group": "Traffic & pavement", "chainage": None,
        "help": "Vehicle damage factor per commercial vehicle class, from the axle load survey.",
        "columns": [
            {"key": "vclass", "label": "Vehicle class", "type": "code", "required": True,
             "codes": {"LCV": "LCV", "BUS": "Bus", "2A": "2-axle truck", "3A": "3-axle truck", "MAV": "Multi-axle vehicle"}},
            {"key": "direction", "label": "Direction", "type": "code", "codes": {"INC": "Increasing", "DEC": "Decreasing", "BOTH": "Both"}},
            {"key": "vdf", "label": "VDF", "type": "number", "required": True, "min": 0, "max": 30},
            {"key": "share", "label": "Share of CV traffic (%)", "type": "number", "min": 0, "max": 100},
            {"key": "samples", "label": "Vehicles weighed", "type": "int", "min": 0, "max": 100000},
        ],
    },
    "PAVDESIGN": {
        "title": "Pavement design", "group": "Traffic & pavement", "chainage": "range",
        "help": "Adopted design per homogeneous section, from the IRC:37 / IRC:58 / IRC:115 workings.",
        "columns": [
            {"key": "pav_type", "label": "Treatment", "type": "code", "required": True,
             "codes": {"NF": "New flexible pavement", "NR": "New rigid pavement", "OL": "Overlay", "RC": "Reconstruction", "WT": "Whitetopping"}},
            {"key": "design_years", "label": "Design period (years)", "type": "int", "min": 5, "max": 40},
            {"key": "msa", "label": "Design traffic (msa)", "type": "number", "min": 0, "max": 1000},
            {"key": "cbr", "label": "Subgrade CBR (%)", "type": "number", "min": 1, "max": 30},
            {"key": "layers", "label": "Layers (e.g. BC 40 + DBM 90 + WMM 250 + GSB 200)", "type": "text", "required": True},
            {"key": "total_mm", "label": "Total thickness (mm)", "type": "number", "min": 0, "max": 2000},
            {"key": "reference", "label": "Design code", "type": "text"},
        ],
    },
    "MATERIAL": {
        "title": "Material sources & tests", "group": "Traffic & pavement", "chainage": None,
        "columns": [
            {"key": "material", "label": "Material", "type": "code", "required": True,
             "codes": {"SOIL": "Borrow soil", "AGG": "Coarse aggregate", "SAND": "Sand", "BIT": "Bitumen", "CEM": "Cement",
                       "STEEL": "Steel", "WATER": "Water", "FLYASH": "Fly ash", "OTH": "Other"}},
            {"key": "source", "label": "Source / quarry", "type": "text", "required": True},
            {"key": "lead_km", "label": "Lead (km)", "type": "number", "min": 0, "max": 1000},
            {"key": "test", "label": "Test", "type": "text"},
            {"key": "result", "label": "Result", "type": "text"},
            {"key": "spec", "label": "Specification limit", "type": "text"},
            {"key": "complies", "label": "Complies", "type": "code", "codes": YN},
        ],
    },
    "ALIGNOPT": {
        "title": "Alignment options", "group": "Alignment & design", "chainage": None,
        "help": "One row per option studied. Mark the recommended option Y.",
        "columns": [
            {"key": "option", "label": "Option", "type": "text", "required": True},
            {"key": "description", "label": "Description", "type": "long", "required": True},
            {"key": "length_km", "label": "Length (km)", "type": "number", "required": True, "min": 0, "max": 1000},
            {"key": "new_km", "label": "Greenfield length (km)", "type": "number", "min": 0, "max": 1000},
            {"key": "la_ha", "label": "Land to acquire (ha)", "type": "number", "min": 0, "max": 100000},
            {"key": "forest_ha", "label": "Forest land (ha)", "type": "number", "min": 0, "max": 100000},
            {"key": "structures", "label": "Structures affected (nos)", "type": "int", "min": 0, "max": 100000},
            {"key": "major_bridges", "label": "Major bridges (nos)", "type": "int", "min": 0, "max": 1000},
            {"key": "cost_cr", "label": "Civil cost (Rs crore)", "type": "number", "min": 0, "max": 1000000},
            {"key": "recommended", "label": "Recommended", "type": "code", "codes": YN},
            {"key": "remark", "label": "Remark", "type": "text"},
        ],
    },
    "PROW": {
        "title": "Proposed ROW", "group": "Alignment & design", "chainage": "range", "coverage": "full",
        "help": "Existing and proposed right of way, stretch by stretch, on the design chainage.",
        "columns": [
            {"key": "existing_row", "label": "Existing ROW (m)", "type": "number", "min": 0, "max": 200},
            {"key": "proposed_row", "label": "Proposed ROW (m)", "type": "number", "required": True, "min": 3, "max": 200},
            {"key": "widening", "label": "Widening", "type": "code", "required": True,
             "codes": {"CON": "Concentric", "LHS": "Eccentric, left", "RHS": "Eccentric, right", "NEW": "New alignment / bypass", "NIL": "No widening"}},
            {"key": "remark", "label": "Remark", "type": "text"},
        ],
    },
    "TCS": {
        "title": "Typical cross-sections", "group": "Alignment & design", "chainage": "range",
        "columns": [
            {"key": "tcs", "label": "TCS", "type": "text", "required": True},
            {"key": "description", "label": "Description", "type": "long", "required": True},
            {"key": "carriageway", "label": "Carriageway (e.g. 2 x 7.0 m)", "type": "text"},
            {"key": "remark", "label": "Remark", "type": "text"},
        ],
    },
    "PROPSTRUCT": {
        "title": "Proposed structures", "group": "Alignment & design", "chainage": "point",
        "help": "Every structure on the design chainage and what is proposed for it.",
        "columns": [
            {"key": "str_type", "label": "Type", "type": "code", "required": True, "codes": STRUCT_CODES},
            {"key": "proposal", "label": "Proposal", "type": "code", "required": True,
             "codes": {"RET": "Retain", "WID": "Widen", "REC": "Reconstruct", "NEW": "New", "REP": "Repair"}},
            {"key": "spans", "label": "Span arrangement (nos x span m) / pipe dia", "type": "text"},
            {"key": "width", "label": "Width (m)", "type": "number", "min": 0, "max": 100},
            {"key": "remark", "label": "Remark", "type": "text"},
        ],
    },
    "FACILITY": {
        "title": "Project facilities", "group": "Alignment & design", "chainage": "point",
        "help": "Junction improvements, bus shelters, truck lay-byes, toll plaza, wayside amenities, lighting.",
        "columns": [
            {"key": "kind", "label": "Facility", "type": "code", "required": True,
             "codes": {"JN": "Junction improvement", "BUS": "Bus shelter / bay", "TLB": "Truck lay-bye", "TOLL": "Toll plaza",
                       "WSA": "Wayside amenity", "SR": "Service road", "LIGHT": "Lighting", "OTH": "Other"}},
            {"key": "side", "label": "Side", "type": "code", "codes": SIDE3},
            {"key": "details", "label": "Details", "type": "text", "required": True},
        ],
    },
    "COST": {
        "title": "Cost estimate", "group": "Cost & economics", "chainage": None,
        "help": "Cost abstract heads in Rs crore, from the estimate workbook. Totals and per-km cost are worked out by the system.",
        "columns": [
            {"key": "estimate", "label": "Estimate", "type": "code", "required": True, "codes": {"FS": "Feasibility", "DPR": "Detailed project report"}},
            {"key": "head", "label": "Head", "type": "code", "required": True,
             "codes": {"CIVIL": "Civil works", "LA": "Land acquisition", "UTIL": "Utility shifting", "ENV": "Environment & forest",
                       "RR": "Resettlement & rehabilitation", "CONT": "Contingencies", "SUP": "Supervision / agency charges",
                       "ESC": "Escalation", "MAINT": "Maintenance", "OTH": "Other"}},
            {"key": "description", "label": "Description", "type": "text"},
            {"key": "amount_cr", "label": "Amount (Rs crore)", "type": "number", "required": True, "min": 0, "max": 1000000},
        ],
    },
    "ECON": {
        "title": "Economic & financial analysis", "group": "Cost & economics", "chainage": None,
        "help": "Results from the HDM-4 / EIRR-FIRR workbook, one row per scenario.",
        "columns": [
            {"key": "scenario", "label": "Scenario", "type": "text", "required": True},
            {"key": "eirr", "label": "EIRR (%)", "type": "number", "min": -100, "max": 200},
            {"key": "firr", "label": "FIRR (%)", "type": "number", "min": -100, "max": 200},
            {"key": "npv_cr", "label": "ENPV (Rs crore)", "type": "number", "min": -1000000, "max": 1000000},
            {"key": "bc_ratio", "label": "B/C ratio", "type": "number", "min": 0, "max": 100},
            {"key": "remark", "label": "Remark", "type": "text"},
        ],
    },
    "LAVILLAGE": {
        "title": "Land acquisition tracker", "group": "Land acquisition", "chainage": None,
        "help": "One row per village. Fill the columns as the process moves: 3a, 3A, JMS, 3D, award (3G), 3E and possession. "
                "LA-I, LA-II, Award and Possession reports all read this one table.",
        "columns": [
            {"key": "village", "label": "Village", "type": "text", "required": True},
            {"key": "taluka", "label": "Taluka", "type": "text"},
            {"key": "district", "label": "District", "type": "text"},
            {"key": "cala", "label": "CALA", "type": "text"},
            {"key": "stretch", "label": "Design chainage stretch", "type": "text"},
            {"key": "survey_nos", "label": "Survey nos affected", "type": "int", "min": 0, "max": 100000},
            {"key": "govt_ha", "label": "Govt land (ha)", "type": "number", "min": 0, "max": 100000},
            {"key": "private_ha", "label": "Private land (ha)", "type": "number", "min": 0, "max": 100000},
            {"key": "forest_ha", "label": "Forest land (ha)", "type": "number", "min": 0, "max": 100000},
            {"key": "structures", "label": "Structures affected (nos)", "type": "int", "min": 0, "max": 100000},
            {"key": "est_cr", "label": "Estimated LA cost (Rs crore)", "type": "number", "min": 0, "max": 1000000},
            {"key": "n3a", "label": "3a published", "type": "date"},
            {"key": "n3A", "label": "3A published", "type": "date"},
            {"key": "jms", "label": "JMS done", "type": "date"},
            {"key": "n3D", "label": "3D published", "type": "date"},
            {"key": "award_date", "label": "Award (3G) declared", "type": "date"},
            {"key": "award_cr", "label": "Award amount (Rs crore)", "type": "number", "min": 0, "max": 1000000},
            {"key": "claims", "label": "Claims received (nos)", "type": "int", "min": 0, "max": 100000},
            {"key": "disbursed_cr", "label": "Disbursed (Rs crore)", "type": "number", "min": 0, "max": 1000000},
            {"key": "n3E", "label": "3E notice", "type": "date"},
            {"key": "lpc_date", "label": "Possession certificate", "type": "date"},
            {"key": "possessed_ha", "label": "Land in possession (ha)", "type": "number", "min": 0, "max": 100000},
        ],
    },
    "LAISSUES": {
        "title": "LA issues & next steps", "group": "Land acquisition", "chainage": None,
        "columns": [
            {"key": "issue", "label": "Issue", "type": "long", "required": True},
            {"key": "village", "label": "Village", "type": "text"},
            {"key": "action", "label": "Action / next step", "type": "long"},
            {"key": "owner", "label": "With", "type": "text"},
            {"key": "target", "label": "Target date", "type": "date"},
        ],
    },
    "UTILSHIFT": {
        "title": "Utility shifting", "group": "Utilities & clearances", "chainage": "range",
        "help": "Every utility inside the proposed ROW that has to move, with the owning agency and the status of its proposal.",
        "columns": [
            {"key": "utility", "label": "Utility", "type": "code", "required": True,
             "codes": {"HT": "HT line / tower", "LT": "LT line", "TRF": "Transformer", "WS": "Water supply line", "SEW": "Sewer / drain",
                       "OFC": "OFC / telecom cable", "GAS": "Gas pipeline", "ADV": "Hoarding / advertisement", "OTH": "Other"}},
            {"key": "agency", "label": "Owning agency", "type": "text", "required": True},
            {"key": "side", "label": "Side", "type": "code", "codes": SIDE3},
            {"key": "placement", "label": "Placement", "type": "code", "codes": {"S": "Surface / overhead", "U": "Underground"}},
            {"key": "qty", "label": "Quantity", "type": "number", "min": 0, "max": 1000000},
            {"key": "unit", "label": "Unit", "type": "text"},
            {"key": "estimate_lakh", "label": "Shifting estimate (Rs lakh)", "type": "number", "min": 0, "max": 10000000},
            {"key": "status", "label": "Status", "type": "code", "required": True,
             "codes": {"ID": "Identified", "PROP": "Proposal submitted", "EST": "Estimate received", "APP": "Approved", "SHIFT": "Shifted"}},
            {"key": "proposal_date", "label": "Proposal date", "type": "date"},
            {"key": "approval_date", "label": "Approval date", "type": "date"},
            {"key": "remark", "label": "Remark", "type": "text"},
        ],
    },
    "CLEARANCE": {
        "title": "Clearances", "group": "Utilities & clearances", "chainage": None,
        "help": "One row per clearance. Mark 'Required' N with the reason in Extent when a clearance is not applicable, so the report can say so.",
        "columns": [
            {"key": "kind", "label": "Clearance", "type": "code", "required": True,
             "codes": {"ENV": "Environment", "FOREST": "Forest", "WILDLIFE": "Wildlife", "CRZ": "CRZ", "RAILWAY": "Railway (ROB/RUB)",
                       "IRRIGATION": "Irrigation", "TREE": "Tree felling", "ARCH": "Archaeology", "NH": "NH / other road authority", "OTH": "Other"}},
            {"key": "required", "label": "Required", "type": "code", "required": True, "codes": YN},
            {"key": "authority", "label": "Authority", "type": "text"},
            {"key": "extent", "label": "Extent / reason", "type": "long"},
            {"key": "area_ha", "label": "Area (ha)", "type": "number", "min": 0, "max": 100000},
            {"key": "applied_date", "label": "Proposal submitted", "type": "date"},
            {"key": "status", "label": "Status", "type": "code", "required": True,
             "codes": {"NR": "Not required", "ID": "Identified", "PREP": "Proposal under preparation", "SUB": "Proposal submitted",
                       "PEND": "Under review", "APP": "Approved"}},
            {"key": "approved_date", "label": "Approved on", "type": "date"},
            {"key": "next_step", "label": "Next step / issue", "type": "long"},
        ],
    },
    "TREES": {
        "title": "Trees to be felled", "group": "Utilities & clearances", "chainage": "range",
        "columns": [
            {"key": "girth", "label": "Girth class", "type": "text", "required": True},
            {"key": "species", "label": "Species", "type": "text"},
            {"key": "nos", "label": "Number", "type": "int", "required": True, "min": 0, "max": 1000000},
            {"key": "value_lakh", "label": "Value as per DFO (Rs lakh)", "type": "number", "min": 0, "max": 1000000},
        ],
    },
    "CONSULT": {
        "title": "Consultations", "group": "Utilities & clearances", "chainage": None,
        "help": "Meetings with affected persons, NGOs, government agencies and utility owners.",
        "columns": [
            {"key": "date", "label": "Date", "type": "date", "required": True},
            {"key": "with_whom", "label": "With", "type": "code", "required": True,
             "codes": {"AP": "Affected persons", "NGO": "NGO", "GOVT": "Government agency", "UTIL": "Utility agency",
                       "FOREST": "Forest department", "RAIL": "Railways", "PUBLIC": "Public / gram sabha"}},
            {"key": "place", "label": "Place", "type": "text"},
            {"key": "attendees", "label": "Attendees", "type": "text", "required": True},
            {"key": "points", "label": "Points raised / outcome", "type": "long"},
        ],
    },
})

RECCE_FORMS = [f"T{i:02d}" for i in range(1, 13)]


def parse_km(v):
    """'12+500' -> 12.5 ; '12.5' -> 12.5 ; 12500 (metres, > 1000) is NOT guessed. Returns None if blank."""
    if v is None or v == "":
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).strip().replace(" ", "")
    if "+" in s:
        km, m = s.split("+", 1)
        return float(km or 0) + float(m or 0) / 1000.0
    return float(s)


def fmt_km(v):
    """12.5 -> '12+500'"""
    if v is None:
        return ""
    km = int(v + 1e-9)
    m = round((v - km) * 1000)
    if m == 1000:
        km, m = km + 1, 0
    return f"{km}+{m:03d}"


def normalise_row(form: str, values: dict):
    """Clean one row: parse chainages and numbers, upper-case codes, compute derived columns.
    Returns (values, ch_from, ch_to, errors)."""
    spec = FORMS[form]
    out, errors = {}, []
    ch_from = ch_to = None
    if spec.get("chainage") == "range":
        try:
            ch_from = parse_km(values.get("ch_from"))
            ch_to = parse_km(values.get("ch_to"))
        except ValueError:
            errors.append("Chainage must look like 12.500 or 12+500")
        out["ch_from"], out["ch_to"] = ch_from, ch_to
        if ch_from is None or ch_to is None:
            errors.append("From and To chainage are required")
    elif spec.get("chainage") == "point":
        try:
            ch_from = parse_km(values.get("ch"))
        except ValueError:
            errors.append("Chainage must look like 12.500 or 12+500")
        ch_to = ch_from
        out["ch"] = ch_from
        if ch_from is None:
            errors.append("Chainage is required")
    for col in spec["columns"]:
        k, t = col["key"], col["type"]
        v = values.get(k)
        if isinstance(v, str):
            v = v.strip()
        if v in (None, ""):
            v = None
        elif t in ("number", "int"):
            try:
                v = float(str(v).replace(",", ""))
                if t == "int":
                    v = int(round(v))
            except ValueError:
                errors.append(f"{col['label']}: '{v}' is not a number")
                v = None
            if v is not None and ("min" in col and v < col["min"] or "max" in col and v > col["max"]):
                errors.append(f"{col['label']}: {v} is outside {col.get('min')}–{col.get('max')}")
        elif t == "code":
            sv = str(v).strip()
            match = next((c for c in col["codes"] if c.upper() == sv.upper()), None)
            if match is None:   # accept the label too ("Good" for G)
                match = next((c for c, lbl in col["codes"].items() if lbl.upper() == sv.upper()), None)
            if match is None:
                errors.append(f"{col['label']}: '{sv}' is not one of {', '.join(col['codes'])}")
            v = match
        elif t == "date" and v is not None:
            v = str(v)[:10]
        out[k] = v
    # derived columns
    if form == "T05" and out.get("cross_slope") is not None:
        out["terrain"] = "M" if out["cross_slope"] > 25 else "P"
    if form == "TRAFFIC" and out.get("adt_pcu") is not None:
        out["aadt_pcu"] = round(out["adt_pcu"] * (out.get("sf") or 1.0))
    for col in spec["columns"]:
        if col.get("required") and not col.get("computed") and out.get(col["key"]) in (None, ""):
            errors.append(f"{col['label']} is required")
    return out, ch_from, ch_to, errors


def public_spec():
    """What the front end needs to draw the forms."""
    return {k: {**v, "key": k} for k, v in FORMS.items()}
