"""Expected interactions for the multi-drug QA run, written 2026-12-06 BEFORE any of these lists was run through the app.

Source: standard clinical pharmacology knowledge, written by an AI assistant (Claude), NOT checked by a pharmacist. Use as a QA
reference for spotting obvious errors, not as validation data for the paper.

Each expected pair: (drug_a, drug_b, importance, kind, detail)
  importance: major | moderate | minor
  kind:       pk_up   = perpetrator raises victim exposure      (detail: perpetrator, victim, enzyme/transporter)
              pk_down = perpetrator lowers victim exposure       (detail: perpetrator, victim, enzyme)
              prodrug_down = perpetrator lowers activation of a prodrug victim (less effect, not more)
              pd     = pharmacodynamic (detail: effect)
              intended = deliberate combination (boosting)
Pairs not listed are expected to have no clinically important interaction; the system may still report records or rules for them.
"""
LISTS = {
 "L3a": ["warfarin", "fluconazole", "aspirin"],
 "L3b": ["simvastatin", "clarithromycin", "amlodipine"],
 "L3c": ["fluoxetine", "tramadol", "metoprolol"],
 "L4a": ["digoxin", "amiodarone", "verapamil", "furosemide"],
 "L4b": ["lisinopril", "spironolactone", "ibuprofen", "metformin"],
 "L5a": ["clopidogrel", "omeprazole", "aspirin", "warfarin", "atorvastatin"],
 "L5b": ["carbamazepine", "clarithromycin", "simvastatin", "midazolam", "phenytoin"],
 "L6":  ["ritonavir", "darunavir", "simvastatin", "sildenafil", "midazolam", "rifampicin"],
 "L7":  ["warfarin", "amiodarone", "fluconazole", "ciprofloxacin", "paracetamol", "omeprazole", "sertraline"],
}
E = [
 # L3a
 ("warfarin", "fluconazole", "major", "pk_up", ("fluconazole", "warfarin", "CYP2C9")),
 ("warfarin", "aspirin", "major", "pd", "bleeding"),
 # L3b
 ("simvastatin", "clarithromycin", "major", "pk_up", ("clarithromycin", "simvastatin", "CYP3A4")),
 ("simvastatin", "amlodipine", "moderate", "pk_up", ("amlodipine", "simvastatin", "CYP3A4")),
 ("clarithromycin", "amlodipine", "moderate", "pk_up", ("clarithromycin", "amlodipine", "CYP3A4")),
 # L3c
 ("fluoxetine", "tramadol", "major", "pd", "serotonin syndrome / seizures; also CYP2D6 inhibition lowers tramadol activation"),
 ("fluoxetine", "metoprolol", "moderate", "pk_up", ("fluoxetine", "metoprolol", "CYP2D6")),
 # L4a
 ("digoxin", "amiodarone", "major", "pk_up", ("amiodarone", "digoxin", "P-gp")),
 ("digoxin", "verapamil", "major", "pk_up", ("verapamil", "digoxin", "P-gp")),
 ("digoxin", "furosemide", "moderate", "pd", "hypokalaemia raises digoxin toxicity"),
 ("amiodarone", "verapamil", "major", "pd", "bradycardia / AV block"),
 ("amiodarone", "furosemide", "moderate", "pd", "hypokalaemia raises QT risk"),
 # L4b
 ("lisinopril", "spironolactone", "major", "pd", "hyperkalaemia"),
 ("lisinopril", "ibuprofen", "moderate", "pd", "reduced antihypertensive effect, renal impairment"),
 ("spironolactone", "ibuprofen", "moderate", "pd", "hyperkalaemia, renal impairment, reduced diuretic effect"),
 # L5a
 ("clopidogrel", "omeprazole", "major", "prodrug_down", ("omeprazole", "clopidogrel", "CYP2C19")),
 ("clopidogrel", "aspirin", "moderate", "pd", "bleeding (often intended dual antiplatelet therapy)"),
 ("clopidogrel", "warfarin", "major", "pd", "bleeding"),
 ("aspirin", "warfarin", "major", "pd", "bleeding"),
 ("warfarin", "omeprazole", "minor", "pk_up", ("omeprazole", "warfarin", "CYP2C19")),
 # L5b
 ("carbamazepine", "clarithromycin", "major", "pk_up", ("clarithromycin", "carbamazepine", "CYP3A4")),
 ("carbamazepine", "simvastatin", "moderate", "pk_down", ("carbamazepine", "simvastatin", "CYP3A4")),
 ("carbamazepine", "midazolam", "moderate", "pk_down", ("carbamazepine", "midazolam", "CYP3A4")),
 ("carbamazepine", "phenytoin", "moderate", "pk_down", ("carbamazepine", "phenytoin", "mixed / mutual")),
 ("clarithromycin", "simvastatin", "major", "pk_up", ("clarithromycin", "simvastatin", "CYP3A4")),
 ("clarithromycin", "midazolam", "major", "pk_up", ("clarithromycin", "midazolam", "CYP3A4")),
 ("phenytoin", "simvastatin", "moderate", "pk_down", ("phenytoin", "simvastatin", "CYP3A4")),
 ("phenytoin", "midazolam", "moderate", "pk_down", ("phenytoin", "midazolam", "CYP3A4")),
 ("phenytoin", "clarithromycin", "minor", "pk_down", ("phenytoin", "clarithromycin", "CYP3A4")),
 # L6
 ("ritonavir", "darunavir", "major", "intended", "ritonavir boosts darunavir (CYP3A inhibition); deliberate"),
 ("ritonavir", "simvastatin", "major", "pk_up", ("ritonavir", "simvastatin", "CYP3A4")),
 ("ritonavir", "sildenafil", "major", "pk_up", ("ritonavir", "sildenafil", "CYP3A4")),
 ("ritonavir", "midazolam", "major", "pk_up", ("ritonavir", "midazolam", "CYP3A4")),
 ("ritonavir", "rifampicin", "major", "pk_down", ("rifampicin", "ritonavir", "CYP3A4")),
 ("darunavir", "rifampicin", "major", "pk_down", ("rifampicin", "darunavir", "CYP3A4")),
 ("darunavir", "simvastatin", "major", "pk_up", ("darunavir", "simvastatin", "CYP3A4")),
 ("darunavir", "sildenafil", "major", "pk_up", ("darunavir", "sildenafil", "CYP3A4")),
 ("darunavir", "midazolam", "major", "pk_up", ("darunavir", "midazolam", "CYP3A4")),
 ("rifampicin", "simvastatin", "moderate", "pk_down", ("rifampicin", "simvastatin", "CYP3A4")),
 ("rifampicin", "sildenafil", "moderate", "pk_down", ("rifampicin", "sildenafil", "CYP3A4")),
 ("rifampicin", "midazolam", "major", "pk_down", ("rifampicin", "midazolam", "CYP3A4")),
 # L7
 ("warfarin", "amiodarone", "major", "pk_up", ("amiodarone", "warfarin", "CYP2C9")),
 ("warfarin", "ciprofloxacin", "moderate", "pk_up", ("ciprofloxacin", "warfarin", "CYP1A2")),
 ("warfarin", "paracetamol", "moderate", "pd", "raised INR with regular use"),
 ("warfarin", "sertraline", "moderate", "pd", "bleeding"),
 ("amiodarone", "fluconazole", "major", "pd", "QT prolongation"),
 ("amiodarone", "ciprofloxacin", "moderate", "pd", "QT prolongation"),
 ("amiodarone", "sertraline", "minor", "pd", "QT prolongation"),
 ("fluconazole", "ciprofloxacin", "moderate", "pd", "QT prolongation"),
 ("fluconazole", "omeprazole", "minor", "pk_up", ("fluconazole", "omeprazole", "CYP2C19")),
]
