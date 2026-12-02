# ADR-015: Commercial, Costing, and Tax Policies as Configuration, Not Code
Status: Accepted (principle); specific policy values: Deferred to field/accountant validation
Context: research left moisture/katoti practice, price basis, WHT classification/timing (incl.
advances), overhead absorption, toll/amanat accounting, export landed cost UNRESOLVED.
Options: hardcode assumed local practice; block architecture until resolved; policy objects.
Decision: effective-dated, versioned policy objects: DeductionPolicy (typed lines), PriceBasisPolicy
(wet/dry/contract), CostingPolicy (allocation, byproduct, absorption, loss bands, rework),
TaxRule (rate, classification, trigger point advance/invoice/payment). Every financial record
references its policy version. No Pakistani tax rate or commercial constant in code.
Rationale: correctness under uncertainty; auditability; local practices vary by mill/season.
Consequences: policy administration UI needed early; validation interviews become a project phase.
Risks: configuration complexity → sensible defaults marked PROVISIONAL, never presented as law.
Revisit: each policy value upon documented field/accountant confirmation (file 15 register).
