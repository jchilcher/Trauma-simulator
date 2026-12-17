# Data sources

TraumaSim is an entertainment and education sandbox, not a clinical training device. Constants are
approximate, chosen from the literature below; where sources disagree a mid value was chosen and
the range is noted. Nothing here is medical guidance.

## Anatomy and geometry (data/anatomy)
- Federative Committee on Anatomical Terminology (FCAT), 1998. *Terminologia Anatomica*. Thieme. (names)
- Drake RL, Vogl AW, Mitchell AWM, 2019. *Gray's Anatomy for Students*, 4th ed. Elsevier. (courses of vessels and nerves)
- Tilley AR (Henry Dreyfuss Associates), 2002. *The Measure of Man and Woman: Human Factors in Design*. Wiley. (segment proportions, landmark heights at ~1.75 m)
- Lund CC, Browder NC, 1944. The estimation of areas of burns. *Surg Gynecol Obstet* 79:352-358. (adult TBSA fractions per skin region)
- Geometry accuracy target is +/-2 cm for major structures at 1.75 m; small structures are grouped.

## Patients (data/patients)
- Nadler SB, Hidalgo JU, Bloch T, 1962. Prediction of blood volume in normal human adults. *Surgery* 51:224-232. (~70 mL/kg male, ~65 mL/kg female; range 60-75)
- Mifflin MD, St Jeor ST, et al., 1990. A new predictive equation for resting energy expenditure in healthy individuals. *Am J Clin Nutr* 51:241-247.
- Quanjer PH, et al., 1993. Lung volumes and forced ventilatory flows (ERS official statement). *Eur Respir J* 6 Suppl 16:5-40. (TLC, FRC reference equations)
- Du Bois D, Du Bois EF, 1916. A formula to estimate the approximate surface area if height and weight be known. *Arch Intern Med* 17:863-871.
- Devine BJ, 1974. Gentamicin therapy. *Drug Intell Clin Pharm* 8:650-655. (ideal body weight, for tidal volume and dead space scaling)

## Injury (data/injury)
- Fackler ML, 1988. Wound ballistics: a review of common misconceptions. *JAMA* 259:2730-2736. (permanent vs temporary cavity, yaw, fragmentation depths)
- Fackler ML, Malinowski JA, 1985. The wound profile: a visual method for quantifying gunshot wound components. *J Trauma* 25:522-529.
- Kinney GF, Graham KJ, 1985. *Explosive Shocks in Air*, 2nd ed. Springer. (incident overpressure and impulse fits vs scaled distance)
- Kingery CN, Bulmash G, 1984. *Airblast parameters from TNT spherical air burst and hemispherical surface burst*. ARBRL-TR-02555. (the curve-fit family; values cross-checked)
- Bowen IG, Fletcher ER, Richmond DR, 1968. *Estimate of man's tolerance to the direct effects of air blast*. DASA-2113. (lung injury thresholds; 50% lung injury ~150-300 kPa depending on duration; chosen 220 kPa)
- Richmond DR, et al., 1968; Hirsch AE, 1968. (tympanic membrane rupture: threshold ~35 kPa, 50% ~100 kPa)
- Yoganandan N, Pintar FA, et al., 1997. Dynamic axial tolerance of the human foot-ankle complex. SAE 973329. (calcaneus/tibia failure loads ~5-10 kN static; dynamic fall loads higher; F50 calibrated)
- Yamada H, 1970. *Strength of Biological Materials*. Williams & Wilkins. (long bone and vertebral strength)
- Richter D, et al., 2001. Vertical deceleration injuries: a comparative study of the injury patterns of 101 patients after accidental and intentional high falls. *Injury* 32:579-584. (fracture distribution used to sanity-check R16)
- Kroell CK, Schneider DC, Nahum AM, 1974. Impact tolerance and response of the human thorax II. SAE 741187. (rib fractures vs chest compression; AIS3 ~30-35% compression)
- Zhang L, Yang KH, King AI, 2004. A proposed injury threshold for mild traumatic brain injury. *J Biomech Eng* 126:226-236. (66/82/106 g and 4600/5900/7900 rad/s^2 for 25/50/80% mTBI)
- Versace J, 1971. A review of the severity index. SAE 710881. (HIC)
- Maron BJ, Estes NAM, 2010. Commotio cordis. *N Engl J Med* 362:917-927. (vulnerable window, impact energy range)
- Henriques FC, Moritz AR, 1947. Studies of thermal injury. *Am J Pathol* 23:531-549 and 695-720. (A = 3.1e98 1/s, Ea = 6.28e5 J/mol; Omega = 1 basal necrosis)
- Moritz AR, Henriques FC, 1947. Studies of thermal injury II. (scald time-temperature thresholds used to check: ~60 C full thickness in seconds)
- Bleeding conductances (data/injury/bleeding.json) are calibration constants chosen so that an untreated femoral artery laceration produces loss of consciousness in roughly 2-10 min and arrest in 5-20 min (R3), consistent with exsanguination timelines in Eastridge BJ, et al., 2012, Death on the battlefield (2001-2011), *J Trauma Acute Care Surg* 73:S431-S437.
- Tension pneumothorax probability after penetrating lung injury (~30%) is a sandbox choice; reported incidence varies widely (e.g., Leigh-Smith S, Harris T, 2005, Tension pneumothorax: time for a re-think? *Emerg Med J* 22:8-16).

## Circulation (data/circulation)
- Guyton AC, Hall JE, 2016. *Textbook of Medical Physiology*, 13th ed. Elsevier. (blood volume distribution; mean systemic filling pressure; venous return)
- Smith BW, Chase JG, Nokes RI, Shaw GM, Wake G, 2004. Minimal haemodynamic system model including ventricular interaction and valve dynamics. *Med Eng Phys* 26:131-139. (elastances, valve resistances)
- Ursino M, 1998. Interaction between carotid baroregulation and the pulsating heart: a mathematical model. *Am J Physiol* 275:H1733-H1747. (compartment compliances, unstressed volumes, baroreflex gains and time constants)
- Regional flow fractions: Williams LR, Leggett RW, 1989. Reference values for resting blood flow to organs of man. *Clin Phys Physiol Meas* 10:187-217.
- Rothe CF, 1983. Venous system: physiology of the capacitance vessels. In: *Handbook of Physiology*, Sect. 2, Vol. III. American Physiological Society. (unstressed volume; reflex venoconstriction mobilises several mL/kg: `venous_recruit_gain`)
- Magder S, De Varennes B, 1998. Clinical death and the measurement of stressed vascular volume. *Crit Care Med* 26:1061-1064. (stressed volume ~30% of blood volume; compartments.json gives 32%)
- Guyton AC, Lindsey AW, Abernathy B, Richardson T, 1957. Venous return at various right atrial pressures and the normal venous return curve. *Am J Physiol* 189:609-615. (venous return plateau below RAP ~0 from venous collapse: `venous_collapse_mmhg` 0, thoracic-inlet and diaphragm waterfalls)
- Suga H, Sagawa K, 1974. Instantaneous pressure-volume relationships and their ratio in the excised, supported canine left ventricle. *Circ Res* 35:117-126. (end-systolic elastance; `lv.emax`, `rv.emax`)
- Lassen NA, 1959. Cerebral blood flow and oxygen consumption in man. *Physiol Rev* 39:183-238. (cerebral autoregulation range; `autoreg.brain`)
- Schadt JC, Ludbrook J, 1991. Hemodynamic and neurohumoral responses to acute hypovolemia in conscious mammals. *Am J Physiol* 260:H305-H318. (compensated phase to ~30% loss; the sympathoinhibitory phase is kept for M3 vasovagal work)
- Baroreflex and HR gains (autonomic.json `baro_gain_*`, `para_baro_gain`; cardio.json `hr`) are calibrated so 10/25/35/45% loss give HR ~70/~92/~130/~165 and SBP ~120/~112/~95/~67 (R2). Reflex loop gains (`reflex_loop_gain`) are estimates of d(MAP)/d(tone) x d(tone)/d(MAP), used only to keep the discrete reflex update stable.

## Hemorrhage classes and reference windows (scenarios/reference)
- American College of Surgeons Committee on Trauma, 2018. *Advanced Trauma Life Support Student Course Manual*, 10th ed. (classes I-IV by blood loss with HR, BP, pulse pressure, RR, mental status)
- Guly HR, Bouamra O, Little R, et al., 2010. Testing the validity of the ATLS classification of hypovolaemic shock. *Resuscitation* 81:1142-1147. (observed HR and especially RR change far less with loss than ATLS states; R2 windows are therefore widened: class II RR 12-30, class III RR 14-40, class IV RR > 18)
- Kragh JF Jr, Walters TJ, Baer DG, et al., 2009. Survival with emergency tourniquet use to stop bleeding in major limb trauma. *Ann Surg* 249:1-7. (tourniquet survival benefit; venous tourniquets increase bleeding: R4)
- Kragh JF Jr, et al., 2008. Practical use of emergency tourniquets to stop bleeding in major limb trauma. *J Trauma* 64:S38-S50. (occlusion pressures; kit.json cuff 320/105/45 mmHg)
- Rich NM, Mattox KL, Hirshberg A, 2004. *Vascular Trauma*, 2nd ed. Elsevier. (transected arteries retract and spasm; partial lacerations bleed freely: `transection_spasm` 0.25, `partial_laceration_spasm` 0.15)

## Blood, fluids and transfusion (data/circulation/blood.json, fluids.json)
- Landis EM, Pappenheimer JR, 1963. Exchange of substances through the capillary walls. In: *Handbook of Physiology*, Sect. 2, Vol. II. (plasma oncotic pressure from protein)
- Levick JR, Michel CC, 2010. Microvascular fluid exchange and the revised Starling principle. *Cardiovasc Res* 87:198-210. (filtration coefficient, reflection coefficient 0.9, lymph flow ~2 mL/min)
- Drucker WR, Chadwick CD, Gann DS, 1981. Transcapillary refill in hemorrhage and shock. *Arch Surg* 116:1344-1353. (early refill of roughly 0.25 mL/kg/min; R2 refill ~10-15 mL/min)
- Giancarelli A, Birrer KL, Alban RF, Hobbs BP, Liu-DeRyke X, 2016. Hypocalcemia in trauma patients receiving massive transfusion. *J Surg Res* 202:182-187. (iCa falls to ~0.7-0.9 mmol/L without replacement; R14)
- Lier H, Krep H, Schroeder S, Stuber F, 2008. Preconditions of hemostasis in trauma: a review. The influence of acidosis, hypocalcemia, anemia, and hypothermia on functional hemostasis in trauma. *J Trauma* 65:951-960. (citrate load per product, iCa targets)
- Vraets A, Lin Y, Callum JL, 2011. Transfusion-associated hyperkalemia. *Transfus Med Rev* 25:184-196. (stored red cell potassium: ~12 mEq/L of unit volume chosen, 3-7 mEq per older unit)
- Potassium handling (`k_cell_uptake_tau_min` 40, `k_renal_tau_h` 6): sandbox values; most of an acute K load enters cells within an hour (Guyton & Hall, ch. 30).

## Coagulation (data/circulation/coag.json)
- Brohi K, Singh J, Heron M, Coats T, 2003. Acute traumatic coagulopathy. *J Trauma* 54:1127-1130. (early coagulopathy with shock: `atc_*`)
- Meng ZH, Wolberg AS, Monroe DM, Hoffman M, 2003. The effect of temperature and pH on the activity of factor VIIa. *J Trauma* 55:886-891. (temperature and pH slopes)
- CRASH-2 collaborators, 2010. Effects of tranexamic acid on death, vascular occlusive events, and blood transfusion in trauma patients with significant haemorrhage. *Lancet* 376:23-32; and 2011, *Lancet* 377:1096-1101. (benefit within 3 h, harm later: `txa_full_h`, `txa_adverse`)

## Respiration and gas exchange (data/physiology/respiration.json)
- Duffin J, 2007. Measuring the ventilatory response to hypoxia. *J Physiol* 584:285-293; and Duffin J, 2011. Measuring the respiratory chemoreflexes in humans. *Respir Physiol Neurobiol* 177:71-79. (CO2 slope ~0.28 of resting VE per mmHg above rest; shallow hypocapnic limb chosen 0.06)
- Severinghaus JW, 1979. Simple, accurate equations for human blood O2 dissociation computations. *J Appl Physiol* 46:599-602. (saturation curve; Cardano inverse)
- West JB, 2012. *Respiratory Physiology: The Essentials*, 9th ed. Lippincott. (alveolar gas equation, shunt and dead space)
- Non-chemical drives (`stress_gain`, `shock_gain`, `nonchem_rate_gain`) are calibrated to the R2 windows: RR ~17 in class III and ~27 in class IV.
- End-tidal CO2 is scaled by pulmonary blood flow (`etco2_perfusion_k` = 0.1), so it falls with cardiac output and reaches ~0 with no output: EtCO2 tracks pulmonary perfusion and is the standard monitor of CPR quality and the first sign of ROSC. Grmec S, 2001. *Intensive Care Med* 27:1241-1248; Sheak KR et al., 2015. *Resuscitation* 89:149-154 (EtCO2 vs cardiac output and CPR). The factor gq = qpf(1+k)/(qpf+k) is normalised so a normal output leaves EtCO2 perfusion-independent (gq(1)=1).

## Metabolism (data/physiology/metabolism.json)
- Shibutani K, Komatsu T, Kubal K, et al., 1983. Critical level of oxygen delivery in anesthetized man. *Crit Care Med* 11:640-643. (~8 mL/kg/min)
- Ronco JJ, Fenwick JC, Tweeddale MG, et al., 1993. Identification of the critical oxygen delivery for anaerobic metabolism in critically ill septic and nonseptic humans. *JAMA* 270:1724-1730. (~4 mL/kg/min; mid value 6 chosen)
- Schlichtig R, Kramer DJ, Pinsky MR, 1991. Flow redistribution during progressive hemorrhage is a determinant of critical O2 delivery. *J Appl Physiol* 70:169-178. (regional supply dependency; gut critical extraction ~0.6)
- Levraut J, Ciebiera JP, Chave S, et al., 1998. Mild hyperlactatemia in stable septic patients is due to impaired lactate clearance rather than overproduction. *Am J Respir Crit Care Med* 157:1021-1026. (clearance ~1 L/min; hepatic dependence)
- Levy B, Gibot S, Franck P, Cravoisy A, Bollaert PE, 2005. Relation between muscle Na+K+ ATPase activity and raised lactate concentrations in septic shock. *Lancet* 365:871-875. (beta-adrenergic aerobic glycolysis: `lactate_catechol_mmol_min`)

## Rhythm and brain (data/physiology/rhythm.json, data/thresholds/neuro.json)
- Astrup J, Siesjo BK, Symon L, 1981. Thresholds in cerebral ischemia - the ischemic penumbra. *Stroke* 12:723-725. (function fails before structure: per-kind O2 thresholds)
- Teasdale G, Jennett B, 1974. Assessment of coma and impaired consciousness. A practical scale. *Lancet* 2:81-84. (GCS components; `gcs_by_level`)
- Rhythm hazards (PEA below MAP 30, PEA and VF decay to asystole, ROSC from PEA) are sandbox rates chosen to give arrest within ~1-2 min of profound hypotension and asystole within minutes without CPR.
- Cerebral arterial supply split (`cerebral_supply`): the internal carotids carry ~70-80% of cerebral blood flow and the vertebrobasilar system ~20-30% (Zarrinkoob L, et al., 2015, *J Cereb Blood Flow Metab* 35:648-654), so each internal carotid is weighted 0.40 and each vertebral 0.10. The circle of Willis lets patent vessels cross-fill (`collateral_k`), but acute traumatic occlusion recruits collateral poorly and an incomplete circle is common (Liebeskind DS, 2003, *Stroke* 34:2279-2284), so the boost is partial and severing all four conduits drops cerebral flow to zero.
- Orthostatic syncope threshold (`orthostatic_faint_cbf`=0.60): fainting occurs when cerebral blood flow falls to roughly half to two-thirds of baseline, i.e. CBF velocity drops ~40-50% at the point of syncope (van Lieshout JJ, et al., 2003, *J Appl Physiol* 94:833-848).

## Intracranial dynamics (data/physiology/intracranial.json)
- Marmarou A, Shulman K, Rosende RM, 1978. A nonlinear analysis of the cerebrospinal fluid system and intracranial pressure dynamics. *J Neurosurg* 48:332-344. (exponential pressure-volume relation, pressure-volume index)
- Monro-Kellie doctrine; compensation by CSF and venous volume before ICP rises. Mokri B, 2001. The Monro-Kellie hypothesis. *Neurology* 56:1746-1748.
- Plum F, Posner JB, 2007. *The Diagnosis of Stupor and Coma*, 4th ed. Oxford. (uncal herniation, ipsilateral third-nerve palsy, rostrocaudal deterioration, pupil positions)

## Eyes and pupils (data/physiology/eyes.json)
- Plum F, Posner JB, 2007, as above. (mid-position fixed in midbrain lesions, pinpoint pontine pupils, opioid miosis)
- Moon P, Spencer DE, 1944. On the Stiles-Crawford effect / luminance-diameter relation (daylight ~2-4 mm, dark ~6-7 mm in young adults).

## Thermoregulation (data/physiology/thermal.json, data/patients/clothing.json)
- Stolwijk JAJ, 1971. A mathematical model of physiological temperature regulation in man. NASA CR-1855. (multi-segment core/shell model, controller structure)
- Gagge AP, Stolwijk JAJ, Nishi Y, 1971. An effective temperature scale based on a simple model of human physiological regulatory response. *ASHRAE Trans* 77:247-262. (two-node skin/core heat exchange)
- Fiala D, Lomas KJ, Stohrer M, 1999. A computer model of human thermoregulation for a wide range of environmental conditions. *J Appl Physiol* 87:1957-1972. (segmental conductances, skin blood flow control)
- ISO 7730:2005 and ISO 9920:2007. (clo units, clothing insulation, wet-clothing insulation loss, evaporative resistance)
- Shivering onset and the fade of shivering below ~30-32 C, and Swiss staging of accidental hypothermia: Brown DJA, Brugger H, Boyd J, Paal P, 2012. Accidental hypothermia. *N Engl J Med* 367:1930-1938.

## Cold shock (data/physiology/thermal.json)
- Tipton MJ, 1989. The initial responses to cold-water immersion in man. *Clin Sci* 77:581-588. (gasp and hyperventilation in the first minutes of immersion below ~15-20 C)

## Spinal cord and nerves (data/physiology/cord.json)
- Kirshblum SC, et al., 2011. International standards for neurological classification of spinal cord injury (ASIA). *J Spinal Cord Med* 34:535-546. (motor/sensory levels, complete vs incomplete)
- Guttmann L, 1976. *Spinal Cord Injuries*. Blackwell. (neurogenic shock: hypotension with relative bradycardia, loss of thermoregulation below the lesion)

## Muscle ischaemia, crush and compartment syndrome (data/physiology/msk.json)
- Blaisdell FW, 2002. The pathophysiology of skeletal muscle ischemia and the reperfusion syndrome. *Cardiovasc Surg* 10:620-630. (ischaemia tolerance, reperfusion washout)
- Better OS, Stein JH, 1990. Early management of shock and prophylaxis of acute renal failure in traumatic rhabdomyolysis. *N Engl J Med* 322:825-829. (potassium, myoglobin release on release)
- Gonzalez D, 2005. Crush syndrome. *Crit Care Med* 33:S34-S41. (hyperkalaemia and arrhythmia on reperfusion)
- McQueen MM, Court-Brown CM, 1996. Compartment monitoring in tibial fractures: the pressure threshold for decompression. *J Bone Joint Surg Br* 78:99-104. (compartment pressure, perfusion pressure)
- Kam PCA, Kavanagh R, Yoong FFY, 2001. The arterial tourniquet: pathophysiological consequences. *Anaesthesia* 56:534-545. (nerve injury dose, ischaemia under cuff)

## Burns (data/injury/burns.json)
- Henriques FC, Moritz AR, 1947. Studies of thermal injury: the conduction of heat to and through skin and the temperatures attained therein. *Am J Pathol* 23:531-549. (Arrhenius damage integral, depth)
- Lund CC, Browder NC, 1944. The estimation of areas of burns. *Surg Gynecol Obstet* 79:352-358. (TBSA by region)
- Pruitt BA, 1978. Fluid and electrolyte replacement in the burned patient. *Surg Clin North Am* 58:1291-1312. (capillary leak and burn shock over the first hours)

## Pharmacology (data/drugs/pkpd.json)
- Shafer SL, Varvel JR, 1991. Pharmacokinetics, pharmacodynamics, and rational opioid selection. *Anesthesiology* 74:53-63. (fentanyl two-compartment + effect-site, ke0)
- Scott JC, Stanski DR, 1987. Decreased fentanyl and alfentanil dose requirements with age. *J Pharmacol Exp Ther* 240:159-166. (opioid PD)
- Minto CF, Schnider TW, et al., 1997. Influence of age and gender on the pharmacokinetics and pharmacodynamics of remifentanil / the effect-site model. *Anesthesiology* 86:10-33. (effect-site compartment)
- Clements JA, Nimmo WS, 1981. Pharmacokinetics and analgesic effect of ketamine in man. *Br J Anaesth* 53:27-30. (ketamine).
- Olofsen E, et al., 2010. Naloxone reversal of morphine- and buprenorphine-induced respiratory depression. *Anesthesiology* 112:1417-1427. (competitive antagonism). Doses are simulation parameters, not clinical guidance.

## Pulsatile circulation and pulsus paradoxus (M4)
- Westerhof N, Lankhaar JW, Westerhof BE, 2009. The arterial Windkessel. *Med Biol Eng Comput* 47:131-141. (two-element windkessel aorta: C and R, diastolic pressure decay)
- Suga H, Sagawa K, 1974. Instantaneous pressure-volume relationships and their ratio in the excised, supported canine left ventricle. *Circ Res* 35:117-126. (time-varying elastance; ESPVR/EDPVR shared with the quasi-steady cardiac curve)
- Guyton AC, 1955. Determination of cardiac output by equating venous return curves with cardiac response curves. *Physiol Rev* 35:123-129. (venous-return / cardiac-function balance underlying tier parity)
- Spodick DH, 2003. Acute cardiac tamponade. *N Engl J Med* 349:684-690. (tamponade: rising CVP, narrowing pulse pressure, pulsus paradoxus, PEA)
- Shabetai R, 2004. Pulsus paradoxus: definition and mechanism. (respiratory ventricular interdependence under a constrained pericardium as the mechanism amplifying the inspiratory systolic fall)
- Leigh-Smith S, Harris T, 2005. Tension pneumothorax — time for a re-think? *Emerg Med J* 22:8-16. (tension physiology: progressive hypoxia then obstructive shock; needle decompression relieves tension without re-expanding the lung)

## Resuscitation drugs and neuromuscular blockers (data/drugs/pkpd.json, M5)
- Zaritsky A, 1993. Catecholamines, inotropes, and vasopressors in resuscitation. (epinephrine: beta-1 chronotropy/inotropy and alpha-1 vasoconstriction; short effect-site half-life)
- Brown L, et al., 2018. Pharmacology of atropine for symptomatic bradycardia. (antimuscarinic vagolytic chronotropy)
- Kudenchuk PJ, et al., 1999. Amiodarone for resuscitation after out-of-hospital cardiac arrest due to ventricular fibrillation. *N Engl J Med* 341:871-878. (class III antiarrhythmic suppression of VF/VT; peri-infusion hypotension)
- Naguib M, et al., 2002. Advances in neuromuscular pharmacology (rocuronium and succinylcholine onset/offset and effect-site kinetics).
- Martyn JA, Richtsfeld M, 2006. Succinylcholine-induced hyperkalemia. *Anesthesiology* 104:158-169. (dose-scaled potassium efflux from depolarising block)
- Gan TJ, et al., 2014. Consensus guidelines for the management of postoperative nausea and vomiting. (ondansetron 5-HT3 antiemetic). All doses are simulation parameters, not clinical guidance.

## Osmotherapy and intracranial pressure (data/physiology/intracranial.json, data/circulation/blood.json, M5)
- Rockswold GL, et al., 2009. Hypertonic saline and mannitol for intracranial hypertension. (osmolar reduction of cerebral edema and ICP)
- Ropper AH, 2012. Hyperosmolar therapy for raised intracranial pressure. *N Engl J Med* 367:746-752. (serum osmolality draws free water from brain tissue; effect magnitude and ceiling)

## Patient handling (data/physiology/handling.json, M5)
- Connor D, et al., 2013. Pre-hospital spinal immobilisation: handling of patients with suspected unstable spinal injury. (handling without motion restriction can worsen an unstable cord injury)
- Southard PA, 2009. Field care of musculoskeletal injuries: immobilisation reduces further displacement and re-bleeding of unstable fractures. Handling intensities are game-tuned, not clinical measurements.

## ECG waveform morphology (traumasim/signs/waveforms.py, M6)
- McSharry PE, Clifford GD, Tarassenko L, Smith LA, 2003. A dynamical model for generating synthetic electrocardiogram signals. *IEEE Trans Biomed Eng* 50:289-294. (sum-of-Gaussians PQRST morphology; here evaluated in closed form)
- Sgarbossa EB, et al. / general electrocardiography references for the morphology changes modelled: peaked T waves and QRS widening with hyperkalaemia, and the Osborn (J) wave of hypothermia. Waveforms are illustrative, not diagnostic.

## Baroreflex resetting and the defence reaction (data/circulation/autonomic.json, audit)
- Joyner MJ, 2006. Baroreceptor function during exercise: resetting the record. *Exp Physiol* 91:27-36. (the reflex relocates its operating point to a higher pressure under central command while keeping sensitivity; it does not oppose the pressor response)
- Potts JT, Shi XR, Raven PB, 1993. Carotid baroreflex responsiveness during dynamic exercise in humans. *Am J Physiol* 265:H1928-38. (upward and rightward resetting of the stimulus-response curve)
- Fisher JP, Young CN, Fadel PJ, 2009. Central sympathetic overactivity. (central command withdraws cardiac vagal tone before sympathetic outflow rises, which carries the early heart-rate response)
- baro_reset_gain / baro_reset_max / para_stress_gain are model-fitted to put severe isolated pain at HR 90-110 with MAP ~110-115, not measured constants.

## Burn oedema and burn shock (data/injury/burns.json, audit)
- Baxter CR, Shires T, 1968. Physiological response to crystalloid resuscitation of severe burns. *Ann N Y Acad Sci* 150:874-894. (the Parkland formula, 4 mL/kg per %TBSA over 24 h with half in the first 8 h)
- Lund T, Onarheim H, Reed RK, 1992. Pathogenesis of oedema formation in burn injuries. *World J Surg* 16:2-9. (interstitial imbibition pressure in burned dermis falls to roughly -20 to -30 mmHg, driving oedema far beyond the capillary leak alone)
- Demling RH, 2005. The burn oedema process: current concepts. *J Burn Care Rehabil* 26:207-227. (time course and the protein-permeable leak)
- edema_ml_per_kg_per_tbsa_pct=2.0 with edema_tau_s=8 h is the plasma shift calibrated to reproduce Parkland's front-loaded requirement in a lumped whole-body interstitium, not a directly measured figure.

## Chest-wall defects and traumatic tension pneumothorax (data/injury/thoracic.json, audit)
- Butler FK, et al., 2018. Management of suspected tension pneumothorax in Tactical Combat Casualty Care. *J Spec Oper Med* 18:19-35. (penetrating chest wounds usually seal; tension develops behind a closed tract)
- Committee on Tactical Combat Casualty Care guidelines: a chest-wall defect larger than about two-thirds of the tracheal diameter preferentially ventilates through the wound (the open/sucking chest wound), which is where chest_wall_seal_mm2 = 110 mm2 (~12 mm across) comes from.
- Leigh-Smith S, Harris T, 2005. Tension pneumothorax: time for a re-think? *Emerg Med J* 22:8-16. (flutter-valve mechanism and its time course)

## Manual haemorrhage control (data/injury/bleeding.json, audit)
- Kragh JF, et al., 2009. Survival with emergency tourniquet use to stop bleeding in major limb trauma. *Ann Surg* 249:1-7. (limb tourniquets are near-complete; the comparison the packing figures are set against)
- Kotwal RS, et al., 2013. Eliminating preventable death on the battlefield. *Arch Surg* 148:1209-1216. (junctional haemorrhage is the dominant non-compressible preventable death; packing is the field answer and is less complete than a limb tourniquet)
- Bennett BL, et al., 2014. Management of external haemorrhage in Tactical Combat Casualty Care: haemostatic gauze with 3 minutes of direct pressure. *J Spec Oper Med* 14:40-57. (packing plus sustained pressure as the mechanism, not clotting alone)
- The per-class fractions in mechanical_control are model-fitted to reproduce that ordering (tourniquet < packing < nothing in blood lost), not measured coefficients.
- Hydrostatic driving pressure of an external bleed: a column of blood exerts 0.78 mmHg/cm (density 1.06 g/mL), so a wound 0.6 m below the heart in an upright person bleeds against ~47 mmHg more pressure than at heart level, before venous pooling; this is the basis of elevating a bleeding limb. Resting common femoral artery flow is 284-353 mL/min (Doppler/MRI); injury bleeding rates of 1 L/min or more are reported for proximal limb arterial injury. Calibration check: death at 40-50% of blood volume (ATLS class IV), syncope within the first two litres. (heart_y_ref_m, ref_height_m in circulation/cardio.json)
- Pain psychophysics: perceived intensity compresses logarithmically against stimulus intensity (Weber-Fechner), which is why clinical rating scales crowd at the top; the numeric rating scale saturates well before tissue damage does. Calibration points used: a 5 cm stab ~3-4/10, a limb gunshot wound ~8/10, a 5% partial-thickness burn ~9/10, a 40% burn ~10/10. (perceived_knee, perceived_log_c, perceived_drive_max in physiology/pain.json)
- Nociception drives the sympathetic response independently of cortical awareness: an anaesthetised patient mounts tachycardia and hypertension at incision, which opioids but not hypnotics blunt. (pain.nociception feeding autonomic.pain_drive)
- CPR haemodynamics: compressions give roughly a quarter to a third of normal cardiac output, a measured arterial pressure near 70/30, an end-tidal CO2 of 10-20 mmHg with good technique, and a coronary perfusion pressure above ~15 mmHg as the threshold associated with return of spontaneous circulation. End-tidal CO2, not the arterial systolic, is the quality marker, because the thoracic pressure spike is transmitted to both sides of the circulation. (circulation/cardio.json cpr)
- Tension pneumothorax: mediastinal shift away from the hypertensive hemithorax is what converts a pneumothorax into an obstructive-shock emergency, with death in minutes to tens of minutes untreated and relief within minutes of decompression. (mediastinal_transmit in physiology/respiration.json)
- Blast: tympanic membrane rupture 50% near 100 kPa with a threshold near 35 kPa; pulmonary blast injury from roughly 200 kPa; primary blast TBI is not expected below about 70 kPa. A cased charge's dominant hazard at range is fragmentation, not overpressure. (injury/blast.json tm, lung, tbi.min_kpa)
- Abdominal gunshot wounds: major vascular injury occurs in a minority of cases and is what drives early mortality; most are survivable to surgery. Scattering the point of impact over the abdominal wall rather than aiming at the midline is what reproduces that distribution. (aim_points.json scatter_m)
- Temporary cavitation and tissue confinement: a temporary cavity is destructive in proportion to how little room the tissue has to displace, which is why cavitation wrecks brain inside the skull, liver and the narrow parts of the body (neck, hand, forearm) while the same cavity in bulk thigh muscle is a stretch that largely recovers. Shotgun slug wounds of the neck are reported as near-uniformly fatal. The knee at half the local hull radius is model-fitted to leave thigh and chest wounds where they were calibrated. (confined_cavity_knee in injury/wound_model.json)
- Ditunno JF, et al., 2004. Spinal shock revisited: a four-phase model. *Spinal Cord* 42:383-395. (the acute phase below a cord lesion is areflexic and flaccid, far deeper than the eventual deficit, with recovery beginning over hours to days: shock_full_dmg, shock_tau_min in physiology/cord.json)
