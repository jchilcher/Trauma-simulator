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
