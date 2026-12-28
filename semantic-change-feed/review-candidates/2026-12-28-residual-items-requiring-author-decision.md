# SCF — author decisions resolved

**Review date:** 2026-12-28  
**Branch:** `scf/record-verified-residuals-2026-12-28`

All three author decisions from the residual-candidate review have been resolved and applied in this branch.

## Resolved decisions

### 1. Facebook — Merge Failure / John Smith illustration

[Facebook post](https://www.facebook.com/photo.php?fbid=1615355887274382&set=a=415616313915018&type=3)

**Decision:** Same illustration as the Bluesky and Tumblr appearances.

**Applied:** Added Facebook as an additional representation of `merge-failure-john-smith-example` and as a source/channel in SCF-2026-092. It remains one underlying explanatory asset and one SCF event.

### 2. Instagram — Skill promotion

[Instagram post](https://www.instagram.com/p/Df2VbTBgHm6/)

**Decision:** The post promotes a Skill; it does not add a new DIO/ODI example, concept or explanatory visual.

**Applied:** Excluded from SCF. No event or distribution record was created.

### 3. ResearchGate — Taxonomic Note version identity

[ResearchGate record](https://www.researchgate.net/publication/415499566_From_Entity_Resolution_Anomalies_to_Reconstruction_Failure_Modes_A_Taxonomic_Note_Following_Minimum_Viable_Digital_Identity_Optimization_DIO)  
[Canonical Zenodo version 10.5281/zenodo.23269323](https://doi.org/10.5281/zenodo.23269323)

**Decision:** Same version as Zenodo 10.5281/zenodo.23269323.

**Applied:** Changed the ResearchGate relation from pending to author-verified identical-version in `metadata/distributions.json`; appended SCF-2026-094 as a distribution event dated by author confirmation/documentation on 28 December 2026. No independent file-hash comparison is claimed.

## Result

There are no remaining author decisions from this residual-candidate batch. The three outcomes are reflected in the SCF feed and distribution registry; the Instagram Skill promotion is explicitly excluded.
