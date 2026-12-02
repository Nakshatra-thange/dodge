"""
Realistic SAP AMS incident patterns used to generate SYNTHETIC tickets.

Each pattern describes one recurring incident type. The ground-truth fields
(automation_class, risk) are ONLY used to validate Scout's output later.
Scout itself never sees them.
"""

import random

# ---------- placeholder value generators (same placeholder = same value per ticket) ----------

PLANTS = ["1000", "1010", "2000", "DE01", "US02", "IN03", "FR01", "UK01"]
PARTNERS = ["WALMART_US", "CARREFOUR_FR", "TESCO_UK", "RELIANCE_IN", "METRO_DE", "COSTCO_US"]
MSG_TYPES = ["ORDERS", "DESADV", "INVOIC", "ORDRSP", "SHPMNT"]
JOBS = ["Z_SD_BILLING_DUE_LIST", "ZSD_DELIVERY_CREATE_NIGHT", "Z_MM_GR_RECON_BATCH",
        "ZSD_ORDER_BLOCK_RELEASE", "Z_FI_OPEN_ITEM_SYNC"]
ROLES = ["Z_SD_CLERK", "Z_MM_BUYER", "Z_FI_ACCOUNTANT", "Z_WM_OPERATOR", "Z_SD_MANAGER"]
AUTH_OBJECTS = ["V_VBAK_VKO", "M_BEST_EKG", "F_BKPF_BUK", "M_MSEG_WWA", "S_TCODE"]
USERS = ["rkumar", "asmith", "mlopez", "jchen", "spatel", "tmuller", "nbrown", "lfischer"]
CUSTOM_PROGS = ["ZMRP_LOTSIZE_ADJ", "ZPP_PLAN_ORDER_EXT", "ZMM_SOURCE_LIST_UPD"]
OUTPUT_TYPES = ["LD00", "BA00", "RD00", "ZINV"]
COND_TYPES = ["PR00", "K007", "ZPR1", "MWST"]


class Filler(dict):
    """format_map helper: generates a value on first use and reuses it afterwards."""

    def __init__(self, rng: random.Random):
        super().__init__()
        self.rng = rng
        self.gens = {
            "idoc": lambda r: str(r.randint(10**15, 10**16 - 1)),
            "plant": lambda r: r.choice(PLANTS),
            "partner": lambda r: r.choice(PARTNERS),
            "msgtype": lambda r: r.choice(MSG_TYPES),
            "material": lambda r: str(r.randint(10**6, 10**7 - 1)),
            "job": lambda r: r.choice(JOBS),
            "role": lambda r: r.choice(ROLES),
            "authobj": lambda r: r.choice(AUTH_OBJECTS),
            "user": lambda r: f"{r.choice(USERS)}{r.randint(1, 99)}",
            "prog": lambda r: r.choice(CUSTOM_PROGS),
            "outtype": lambda r: r.choice(OUTPUT_TYPES),
            "cond": lambda r: r.choice(COND_TYPES),
            "order": lambda r: "45" + str(r.randint(10**7, 10**8 - 1)),
            "delivery": lambda r: "80" + str(r.randint(10**7, 10**8 - 1)),
            "minutes": lambda r: str(r.randint(95, 480)),
            "tr": lambda r: f"DEVK9{r.randint(10000, 99999)}",
            "rc": lambda r: r.choice(["8", "12"]),
            "period": lambda r: r.choice(["10/2026", "11/2026", "09/2026", "12/2026"]),
        }

    def __missing__(self, key):
        value = self.gens[key](self.rng)
        self[key] = value
        return value


# ---------- the patterns ----------
# weight      : relative ticket volume
# hours_mean/sd: handling time per ticket
# consistency : probability the resolver uses the same fix (high = automatable)
# automation_class (ground truth): self_heal | human_in_loop | needs_dev | manual

PATTERNS = [
    {
        "id": "idoc_status_51",
        "category": "Integration", "module": "SD", "group": "AMS-L2-Integration",
        "weight": 22, "hours_mean": 1.5, "hours_sd": 0.6, "consistency": 0.92,
        "automation_class": "self_heal", "risk": "low",
        "short": [
            "IDoc {idoc} stuck in status 51",
            "Inbound {msgtype} IDoc failed - status 51 application document not posted",
            "IDoc error 51 for partner {partner}",
        ],
        "desc": [
            "Inbound IDoc {idoc} message type {msgtype} from {partner} is in status 51. Order not created. Customer waiting for confirmation.",
            "Multiple {msgtype} IDocs failing with status 51 since morning. Example IDoc {idoc}. Seen in WE02 and BD87.",
            "gATP related IDoc {idoc} ended in error 51, material {material} not extended to plant {plant}.",
        ],
        "fix_main": [
            "Checked IDoc {idoc} in BD87. Error was material {material} missing in plant {plant}. Extended material view via MM01 and reprocessed IDoc with BD87. Status now 53.",
            "Root cause: master data missing for material {material} plant {plant}. Corrected data and reprocessed in BD87, IDoc posted successfully (status 53).",
        ],
        "fix_alt": [
            "Reprocessed IDoc {idoc} via WE19 after manual correction of segment data.",
        ],
    },
    {
        "id": "idoc_status_56",
        "category": "Integration", "module": "SD", "group": "AMS-L2-Integration",
        "weight": 10, "hours_mean": 1.0, "hours_sd": 0.4, "consistency": 0.90,
        "automation_class": "self_heal", "risk": "low",
        "short": [
            "IDoc {idoc} status 56 - partner profile missing",
            "IDoc with errors added (56) from {partner}",
        ],
        "desc": [
            "IDoc {idoc} from {partner} in status 56, EDI partner profile not found for message type {msgtype}. Seen in WE05.",
            "New customer partner {partner} sending {msgtype} IDocs, all land in status 56 with error: partner profile does not exist.",
        ],
        "fix_main": [
            "Partner profile for {partner} missing in WE20 for inbound {msgtype}. Maintained inbound parameters, reprocessed IDoc {idoc} via BD87.",
            "Added inbound partner profile (WE20) for {partner} message type {msgtype}, reprocessed IDocs in BD87, status 53.",
        ],
        "fix_alt": [
            "Partner profile copied from test client and IDoc reprocessed.",
        ],
    },
    {
        "id": "sd_job_overrun",
        "category": "Batch", "module": "SD", "group": "AMS-L2-Basis",
        "weight": 8, "hours_mean": 4.0, "hours_sd": 1.5, "consistency": 0.35,
        "automation_class": "needs_dev", "risk": "medium",
        "short": [
            "Background job {job} running {minutes} minutes",
            "Job {job} cancelled - memory dump overnight",
            "SM37 job {job} exceeded runtime, high memory consumption",
        ],
        "desc": [
            "Background job {job} ran {minutes} minutes and consumed all available memory on app server. Seen in SM37 and ST22 (TSV_TNEW_PAGE_ALLOC_FAILED).",
            "Overnight job {job} cancelled with short dump. Delivery processing delayed for plant {plant}.",
        ],
        "fix_main": [
            "Restarted job {job} with smaller variant and increased memory quota. Recommend code optimisation of custom report, root cause is inefficient select in custom code.",
        ],
        "fix_alt": [
            "Rescheduled job {job} outside peak window. Issue to be analysed by developer.",
            "Split job {job} into two variants, ran manually. Root cause not identified.",
            "Killed job and restarted after basis cleared temp tables.",
        ],
    },
    {
        "id": "auth_failure",
        "category": "Security", "module": "BASIS", "group": "AMS-L1-Service-Desk",
        "weight": 14, "hours_mean": 0.75, "hours_sd": 0.3, "consistency": 0.85,
        "automation_class": "human_in_loop", "risk": "medium",
        "short": [
            "User {user} not authorised to execute transaction",
            "Missing authorization object {authobj} for {user}",
            "No authorization error SU53 {user}",
        ],
        "desc": [
            "User {user} gets message 'You have no authorization' when posting. SU53 shows missing authorization object {authobj}.",
            "{user} cannot access transaction after role change. Authorization check failed for {authobj}.",
        ],
        "fix_main": [
            "Reviewed SU53 for {user}, missing {authobj}. Added to role {role} in PFCG after manager approval, regenerated profile. User confirmed access.",
            "Authorization {authobj} added to role {role} (PFCG), approval from line manager attached, user tested OK.",
        ],
        "fix_alt": [
            "Assigned additional role {role} per manager email.",
        ],
    },
    {
        "id": "password_reset",
        "category": "Access", "module": "BASIS", "group": "AMS-L1-Service-Desk",
        "weight": 16, "hours_mean": 0.25, "hours_sd": 0.1, "consistency": 0.98,
        "automation_class": "self_heal", "risk": "low",
        "short": [
            "Password reset request for {user}",
            "User {user} locked out of SAP",
            "Unlock SAP account {user}",
        ],
        "desc": [
            "User {user} is locked after too many failed login attempts and needs a password reset.",
            "{user} forgot SAP password, requests unlock and new initial password.",
        ],
        "fix_main": [
            "Verified user identity, unlocked {user} in SU01 and set initial password. User must change at next logon.",
            "Account {user} unlocked via SU01, password reset, user informed.",
        ],
        "fix_alt": [
            "Unlocked in SU01.",
        ],
    },
    {
        "id": "mrp_not_planning",
        "category": "Planning", "module": "PP", "group": "AMS-L3-Functional",
        "weight": 6, "hours_mean": 6.0, "hours_sd": 2.5, "consistency": 0.30,
        "automation_class": "needs_dev", "risk": "high",
        "short": [
            "MRP not creating planned orders for material {material}",
            "MRP run result wrong for plant {plant}",
            "Planned orders missing in MD04 for {material}",
        ],
        "desc": [
            "MRP run for plant {plant} does not create planned orders for material {material}. MD04 shows requirement but no receipt element. Issue recurring for two years.",
            "Material {material} not planned although demand exists. Custom program {prog} in user exit suspected.",
        ],
        "fix_main": [
            "Root cause identified in custom program {prog} which overwrites lot size for material {material}. Logic corrected by developer, transport {tr} released.",
        ],
        "fix_alt": [
            "Reran MRP for plant {plant} after correcting MRP type, issue recurs for other materials.",
            "Changed lot sizing procedure in MM02, monitoring.",
            "Planned order created manually as workaround.",
        ],
    },
    {
        "id": "output_not_triggered",
        "category": "Output", "module": "SD", "group": "AMS-L2-Functional",
        "weight": 9, "hours_mean": 1.25, "hours_sd": 0.5, "consistency": 0.80,
        "automation_class": "human_in_loop", "risk": "low",
        "short": [
            "Delivery note output {outtype} not generated for delivery {delivery}",
            "Output not triggered for order {order}",
        ],
        "desc": [
            "Delivery {delivery} created but output type {outtype} was not determined, no print or EDI sent. Customer {partner} waiting for documents.",
            "Order {order} missing output {outtype}. Checked output determination, condition record not found.",
        ],
        "fix_main": [
            "Condition record for output type {outtype} missing for partner {partner}. Created condition record via NACE and reprocessed output for delivery {delivery}.",
            "Maintained output condition record ({outtype}) for {partner} in NACE, repeated output processing, document sent.",
        ],
        "fix_alt": [
            "Triggered output manually via VL02N.",
        ],
    },
    {
        "id": "pricing_error",
        "category": "Pricing", "module": "SD", "group": "AMS-L2-Functional",
        "weight": 7, "hours_mean": 1.5, "hours_sd": 0.7, "consistency": 0.70,
        "automation_class": "human_in_loop", "risk": "high",
        "short": [
            "Pricing error in sales order {order} - condition {cond} missing",
            "Order {order} blocked, no price found",
        ],
        "desc": [
            "Sales order {order} cannot be saved, pricing procedure error: condition record for {cond} not found for material {material}.",
            "Customer {partner} order {order} incomplete, price missing for material {material}. Condition type {cond}.",
        ],
        "fix_main": [
            "No valid condition record for {cond} / material {material}. Created record in VK11 after sales approval, repriced order {order}.",
        ],
        "fix_alt": [
            "Price extended validity date in VK12 per sales manager request.",
            "Manual price entered in order, master data fix pending.",
        ],
    },
    {
        "id": "transport_failure",
        "category": "Change", "module": "BASIS", "group": "AMS-L2-Basis",
        "weight": 4, "hours_mean": 2.5, "hours_sd": 1.0, "consistency": 0.40,
        "automation_class": "manual", "risk": "high",
        "short": [
            "Transport {tr} import failed with RC {rc}",
            "STMS import error for request {tr}",
        ],
        "desc": [
            "Transport request {tr} import into QA ended with return code {rc}. See STMS log, object activation errors.",
            "Import of {tr} failed, dependent transport missing in buffer.",
        ],
        "fix_main": [
            "Missing prerequisite transport imported first, then {tr} re-imported successfully.",
        ],
        "fix_alt": [
            "Re-imported {tr} with ignore-version option after basis approval.",
            "Object locked by other request, released and reimported.",
            "Escalated to developer to correct syntax error in {tr}.",
        ],
    },
    {
        "id": "fi_posting_period",
        "category": "Finance", "module": "FI", "group": "AMS-L3-Functional",
        "weight": 4, "hours_mean": 2.0, "hours_sd": 0.8, "consistency": 0.55,
        "automation_class": "manual", "risk": "high",
        "short": [
            "Cannot post document - posting period {period} closed",
            "FI posting blocked for company code {plant}",
        ],
        "desc": [
            "Finance user {user} cannot post goods receipt, posting period {period} is closed for company code {plant}.",
            "Posting to period {period} rejected. Month-end correction needed urgently.",
        ],
        "fix_main": [
            "Opened posting period {period} temporarily in OB52 after controller approval, document posted, period closed again.",
        ],
        "fix_alt": [
            "Posted document to current period instead, per controller.",
            "Controller declined to reopen period, correction booked next month.",
        ],
    },
    {
        "id": "change_request",
        "category": "Change Request", "module": "SD", "group": "AMS-L3-Development",
        "weight": 5, "hours_mean": 12.0, "hours_sd": 5.0, "consistency": 0.10,
        "automation_class": "needs_dev", "risk": "medium",
        "short": [
            "Enhancement request: add field to delivery report",
            "Change request - new validation in order entry for {partner}",
            "Request to modify custom report for {plant}",
        ],
        "desc": [
            "Business requests an additional field in custom delivery report for plant {plant}. Requirement document attached.",
            "New validation required during sales order entry for customer {partner}. WRICEF needed.",
        ],
        "fix_main": [
            "Requirement analysed, functional spec created, ABAP developed and tested, transport {tr} released.",
        ],
        "fix_alt": [
            "Spec reviewed with business, development effort estimated, work scheduled for next release.",
            "Implemented via BAdI enhancement, regression tested, transport {tr}.",
        ],
    },
]


NOISE_SHORT = [
    "General question about SAP",
    "System slow",
    "Need info on report",
    "Please check",
    "Issue with transaction",
]
NOISE_DESC = [
    "User reports something is not working as expected, please check.",
    "System seems slow today in the afternoon.",
    "Need help understanding how a report works.",
    "Not sure what the problem is, please investigate.",
]
NOISE_FIX = [
    "Checked with user, no issue found.",
    "Provided guidance to user, ticket closed.",
    "Could not reproduce, closed after no response.",
]