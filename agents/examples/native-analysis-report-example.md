# AeroTrace investigation

**Investigation:** inv&#95;analysis&#95;20261219T120224Z&#95;5f571ab7
**Episode:** not linked
**Execution:** completed · **Verification:** review&#95;required

**Synthetic environmental evidence — demonstration only.**

## Executive summary
Backend facts passed exact matching&#46; Model interpretations are withheld pending scientific review&#46;

## Scope
- region: Synthetic Test Region
- time&#95;window: &#123;&#x27;start&#95;time&#x27;&#58; &#x27;2026&#45;12&#45;15T00&#58;00&#58;00&#43;00&#58;00&#x27;, &#x27;end&#95;time&#x27;&#58; &#x27;2026&#45;12&#45;15T04&#58;00&#58;00&#43;00&#58;00&#x27;&#125;
- interval: &#91;start, end&#41;

## Data quality and availability
- pollution: partial
- meteorology: partial
- stagnation: partial
- fire: unavailable
- overlap: unavailable
- trajectory: unavailable
- Raw observations assessed: no
- FIRMS count: unknown
- Temporal overlap: unknown

## Verified backend facts
- Backend reported station&#95;pm25&#95;linear&#95;trend&#58; 7&#46;5 ug/m3/h&#46; — `evidence_235a2b5a15d4c22d`
- Backend reported pm25&#95;regional&#95;mean&#95;hourly&#58; 68&#46;125 ug/m3&#46; — `evidence_321d8418c201259e`
- Backend reported pm25&#95;screening&#95;episode&#58; 3&#46;0 hours&#46; — `evidence_39f1ee862d41aaf1`
- Backend reported pm25&#95;regional&#95;linear&#95;trend&#58; 7&#46;25 ug/m3/h&#46; — `evidence_3fa8e5bd750b2541`
- Backend reported pm25&#95;data&#95;completeness&#58; 1&#46;0 fraction&#46; — `evidence_411c6b76d1f21c15`
- Backend reported era5&#95;mean&#95;wind&#95;speed&#58; 5&#46;0 m/s&#46; — `evidence_582622e88891e68b`
- Backend reported boundary&#95;layer&#95;height&#95;max&#58; 800&#46;0 m&#46; — `evidence_774dba36f59f8174`
- Backend reported station&#95;pm25&#95;linear&#95;trend&#58; 7&#46;0 ug/m3/h&#46; — `evidence_79cc558cf34a8648`
- Backend reported boundary&#95;layer&#95;height&#95;mean&#58; 525&#46;0 m&#46; — `evidence_7d23ef140884f0c3`
- Backend reported ventilation&#95;coefficient&#95;mean&#58; 2625&#46;0 m2/s&#46; — `evidence_a1790399c0fc4959`
- Backend reported pm25&#95;episode&#95;count&#58; 1 episodes&#46; — `evidence_aec0389fc79b6010`
- Backend reported boundary&#95;layer&#95;height&#95;min&#58; 300&#46;0 m&#46; — `evidence_b9afe01a765632f0`
- Backend reported stagnation&#95;cooccurrence&#95;fraction&#58; 0&#46;0 fraction&#46; — `evidence_d77468323b22604d`
- Backend reported era5&#95;mean&#95;wind&#95;direction&#58; 216&#46;86989764584402 degrees&#95;from&#95;north&#46; — `evidence_dc0593740180d65b`
- Backend reported stagnation&#95;low&#95;wind&#95;fraction&#58; 0&#46;0 fraction&#46; — `evidence_e8b3a5cde266bec9`
- Backend reported era5&#95;data&#95;completeness&#58; 1&#46;0 fraction&#46; — `evidence_ee38fcb91b7008f6`
- Backend reported stagnation&#95;shallow&#95;boundary&#95;layer&#95;fraction&#58; 0&#46;5 fraction&#46; — `evidence_f9919d140e9f7036`

## Agent execution and hypotheses
- **Atmospheric Dynamics:** completed; 1 require review; 0 rejected.
- **Regional Transport:** completed; 1 require review; 0 rejected.
- **Chief Forensics:** completed; 3 require review; 0 rejected.
- Restricted dispersion: inconclusive (confidence not calibrated).
- Regional transport: inconclusive (confidence not calibrated).

## Contradictions and shared dependencies
- Opposing evidence: none recorded.
- `era5_synthetic_run`: get&#95;meteorological&#95;analysis, get&#95;pm25&#95;analysis, get&#95;stagnation&#95;analysis
- `openaq_synthetic_run`: get&#95;meteorological&#95;analysis, get&#95;pm25&#95;analysis, get&#95;stagnation&#95;analysis

## Evidence provenance
- `evidence_235a2b5a15d4c22d` (pm25&#95;temporal&#95;trend): embedded provenance
- `evidence_321d8418c201259e` (pm25&#95;summary): embedded provenance
- `evidence_39f1ee862d41aaf1` (pm25&#95;episode&#95;detection): embedded provenance
- `evidence_3fa8e5bd750b2541` (pm25&#95;temporal&#95;trend): embedded provenance
- `evidence_411c6b76d1f21c15` (coverage&#95;report): embedded provenance
- `evidence_582622e88891e68b` (reanalysis): embedded provenance
- `evidence_774dba36f59f8174` (reanalysis): embedded provenance
- `evidence_79cc558cf34a8648` (pm25&#95;temporal&#95;trend): embedded provenance
- `evidence_7d23ef140884f0c3` (reanalysis): embedded provenance
- `evidence_a1790399c0fc4959` (reanalysis): embedded provenance
- `evidence_aec0389fc79b6010` (pm25&#95;episode&#95;summary): embedded provenance
- `evidence_b9afe01a765632f0` (reanalysis): embedded provenance
- `evidence_d77468323b22604d` (reanalysis): embedded provenance
- `evidence_dc0593740180d65b` (reanalysis): embedded provenance
- `evidence_e8b3a5cde266bec9` (reanalysis): embedded provenance
- `evidence_ee38fcb91b7008f6` (reanalysis): embedded provenance
- `evidence_f9919d140e9f7036` (reanalysis): embedded provenance

## Missing evidence and limitations
- FIRMS detection count unknown&#46;
- Temporal overlap not established by the supplied assessment&#46;
- No eligible trajectory supplied&#46;
- No eligible directional PM2&#46;5 trend supplied&#46;
- fire&#58; unavailable&#46;
- overlap&#58; unavailable&#46;
- trajectory&#58; unavailable&#46;
- Missing or opposing evidence does not establish source attribution&#46;
- Only exact backend statements are verified; interpretation requires scientific review&#46;
- Scope and methodology can only be checked to the extent supplied by the backend&#46;
- Deterministic diagnostics identify co&#45;occurrence and meteorological conditions; they do not establish source contribution or causation&#46;
- ERA5 values are reanalysis outputs, not direct ground&#45;station observations&#46;
- NASA FIRMS detections are observed thermal anomalies; they do not establish smoke transport or PM2&#46;5 source contribution&#46;
- NASA FIRMS evidence is unavailable; fire count and proximity cannot be distinguished from missing data &#40;source was not requested&#41;&#46;
- All analysis results are deterministic diagnostics computed from the cited dataset; source attribution remains inconclusive without additional evidence&#46;
- No operational evidence&#45;strength rubric has been approved&#46;
- Internal report only; public coverage, freshness and publication requirements still apply&#46;

## Conclusion
Attribution remains unresolved; the displayed facts do not establish a contribution&#46;

## Original backend assessments (separate from agent interpretation)
- Dataset: `dataset_20261219T120224Z_9c356b5f`
- Analysis: `analysis_20261219T120224Z_5f571ab7`
- Local accumulation under stagnant meteorological conditions: inconclusive; confidence not calibrated; 0 supporting, 0 contradictory references.
- Regional advection or transport: inconclusive; confidence not calibrated; 0 supporting, 0 contradictory references.
- Fire or biomass&#45;burning smoke influence: inconclusive; confidence not calibrated; 0 supporting, 0 contradictory references.
- openaq: available
- era5: available
- firms: not&#95;requested
