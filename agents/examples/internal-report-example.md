# AeroTrace investigation

**Investigation:** INV&#45;DEMO&#45;001
**Episode:** not linked
**Execution:** completed · **Verification:** review&#95;required

**Synthetic environmental evidence — demonstration only.**

## Executive summary
Backend facts passed exact matching&#46; Model interpretations are withheld pending scientific review&#46;

## Scope
- region: &#123;&#x27;name&#x27;&#58; &#x27;Delhi&#45;NCR&#x27;, &#x27;country&#x27;&#58; &#x27;India&#x27;, &#x27;bounding&#95;box&#x27;&#58; &#123;&#x27;south&#x27;&#58; 28&#46;4, &#x27;west&#x27;&#58; 76&#46;8, &#x27;north&#x27;&#58; 28&#46;9, &#x27;east&#x27;&#58; 77&#46;4&#125;&#125;
- time&#95;window: &#123;&#x27;start&#x27;&#58; &#x27;2026&#45;12&#45;01T00&#58;00&#58;00Z&#x27;, &#x27;end&#x27;&#58; &#x27;2026&#45;12&#45;03T23&#58;59&#58;59Z&#x27;, &#x27;timezone&#x27;&#58; &#x27;UTC&#x27;&#125;
- interval: &#91;start, end&#41;

## Data quality and availability
- pollution: partial
- meteorology: partial
- stagnation: partial
- fire: partial
- overlap: partial
- trajectory: unavailable
- Raw observations assessed: no
- FIRMS count: 12
- Temporal overlap: true

## Verified backend facts
- Backend reported mean&#95;pm25&#58; 142&#46;5 ug/m3&#46; — `EVD-PM25-001`
- Backend reported maximum&#95;pm25&#58; 210&#46;0 ug/m3&#46; — `EVD-PM25-001`
- Backend reported minimum&#95;pm25&#58; 85&#46;0 ug/m3&#46; — `EVD-PM25-001`
- Backend reported trend&#58; increasing&#46; — `EVD-PM25-001`
- Backend reported slope&#58; 2&#46;1 ug/m3/hour&#46; — `EVD-PM25-001`
- Backend reported mean&#95;wind&#95;speed&#58; 1&#46;8 m/s&#46; — `EVD-MET-001`
- Backend reported wind&#95;direction&#58; 315&#46;0 degrees&#46; — `EVD-MET-001`
- Backend reported wind&#95;u&#58; &#45;1&#46;2 m/s&#46; — `EVD-MET-001`
- Backend reported wind&#95;v&#58; 1&#46;3 m/s&#46; — `EVD-MET-001`
- Backend reported temperature&#58; 12&#46;5 degC&#46; — `EVD-MET-001`
- Backend reported boundary&#95;layer&#95;height&#58; 180&#46;0 m&#46; — `EVD-MET-001`
- Backend reported minimum&#95;boundary&#95;layer&#95;height&#58; 120&#46;0 m&#46; — `EVD-MET-001`
- Backend reported low&#95;wind&#95;condition&#58; true&#46; — `EVD-STAG-001`
- Backend reported low&#95;boundary&#95;layer&#95;condition&#58; true&#46; — `EVD-STAG-001`
- Backend reported persistence&#95;hours&#58; 18 hours&#46; — `EVD-STAG-001`
- Backend reported detection&#95;count&#58; 12&#46; — `EVD-FIRE-001`
- Backend reported fire&#95;radiative&#95;power&#58; 15&#46;4 MW&#46; — `EVD-FIRE-001`
- Backend reported nearest&#95;distance&#58; 35&#46;2 km&#46; — `EVD-FIRE-001`
- Backend reported overlap&#95;detected&#58; true&#46; — `EVD-OVERLAP-001`
- Backend reported overlapping&#95;fire&#95;detections&#58; 5&#46; — `EVD-OVERLAP-001`
- Backend reported overlap&#95;duration&#58; 8 hours&#46; — `EVD-OVERLAP-001`

## Agent execution and hypotheses
- **Atmospheric Dynamics:** completed; 1 require review; 0 rejected.
- **Regional Transport:** completed; 1 require review; 0 rejected.
- **Chief Forensics:** completed; 3 require review; 0 rejected.
- Restricted dispersion: inconclusive (confidence not calibrated).
- Regional transport: inconclusive (confidence not calibrated).

## Contradictions and shared dependencies
- Opposing evidence: none recorded.
- `PROV-PM25-001`: get&#95;pm25&#95;analysis, get&#95;temporal&#95;overlap&#95;analysis
- `PROV-ERA5-001`: get&#95;meteorological&#95;analysis, get&#95;stagnation&#95;analysis
- `PROV-FIRMS-001`: get&#95;fire&#95;analysis, get&#95;temporal&#95;overlap&#95;analysis

## Evidence provenance
- `EVD-PM25-001` (ground&#95;observation&#95;analysis): `PROV-PM25-001`
- `EVD-MET-001` (reanalysis): `PROV-ERA5-001`
- `EVD-STAG-001` (stagnation&#95;analysis): `PROV-ERA5-001`
- `EVD-FIRE-001` (satellite&#95;fire&#95;detection): `PROV-FIRMS-001`
- `EVD-OVERLAP-001` (temporal&#95;overlap&#95;analysis): `PROV-PM25-001`, `PROV-FIRMS-001`

## Missing evidence and limitations
- No eligible trajectory supplied&#46;
- trajectory&#58; unavailable&#46;
- Missing or opposing evidence does not establish source attribution&#46;
- Only exact backend statements are verified; interpretation requires scientific review&#46;
- Scope and methodology can only be checked to the extent supplied by the backend&#46;
- No operational evidence&#45;strength rubric has been approved&#46;
- Internal report only; public coverage, freshness and publication requirements still apply&#46;

## Conclusion
Attribution remains unresolved; the displayed facts do not establish a contribution&#46;
