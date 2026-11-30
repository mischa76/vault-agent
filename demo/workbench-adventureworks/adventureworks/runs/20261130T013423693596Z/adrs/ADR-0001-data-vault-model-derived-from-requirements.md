# ADR-0001: Data Vault model derived from requirements

**Status:** Proposed
**Date:** 2026-11-30
**Decision makers:** Vault-Agent (generated) — pending human review

## Context

This model was derived automatically by the Vault-Agent pipeline from 87 requirement(s) and 11 business key candidate(s). It records the Data Vault 2.0 structures the modeler chose and traces each back to the requirements that justify it.

## Decision

Model the following Data Vault 2.0 structures.

### Hubs (3)

- **hub_department** — business key `Name`. Register of departments, the organisational units people work in, keyed on department name (decided key). _(requirements: REQ-029, REQ-030)_
- **hub_shift** — business key `Name`. Register of working shifts, keyed on shift name (decided key). _(requirements: REQ-035, REQ-036)_
- **hub_job_candidate** — business key `JobCandidateID`. Job candidates whose applications are held by HR; the source candidate id is the only available key. _(requirements: REQ-065, REQ-069)_

### Links (2)

- **link_business_entity_department_shift** — connects hub_business_entity, hub_department, hub_shift. Employee assignment to a department on a shift over time (EmployeeDepartmentHistory). Unit of work: Employee (BusinessEntityID) + department + shift assignment; StartDate distinguishes stints. Driving key: hub_business_entity. _(requirements: REQ-040, REQ-044, REQ-045, REQ-046, REQ-047, REQ-051, REQ-061, REQ-084)_
- **link_job_candidate_business_entity** — connects hub_job_candidate, hub_business_entity. A candidate record linked to the employee it became when hired. Unit of work: JobCandidateID + hired employee BusinessEntityID. _(requirements: REQ-068, REQ-069, REQ-070, REQ-071, REQ-087)_

### Satellites (9)

- **sat_business_entity_employee_details** — on hub_business_entity; payload: JobTitle, HireDate, SalariedFlag, CurrentFlag, LoginID, ModifiedDate. Employee employment details: job title, hire date, salaried/hourly classification, active status, network login, last-updated timestamp. Source table: Employee. Split rationale: Non-sensitive employment attributes from Employee; holds the source's ModifiedDate once.. _(requirements: REQ-005, REQ-006, REQ-007, REQ-008, REQ-009, REQ-010, REQ-011, REQ-012, REQ-074, REQ-077, REQ-078)_
- **sat_business_entity_employee_sensitive** — on hub_business_entity; payload: NationalIDNumber, BirthDate, Gender, MaritalStatus. Restricted personal data of employees: national ID, date of birth, gender, marital status. Source table: Employee. Split rationale: Split by data classification (PII) for access restriction.. _(requirements: REQ-002, REQ-013, REQ-014, REQ-015, REQ-016, REQ-017, REQ-063)_
- **sat_business_entity_employee_leave** — on hub_business_entity; payload: VacationHours, SickLeaveHours. Leave balance readings (vacation and sick leave hours) captured over time. Source table: Employee. Split rationale: Leave balances change at a much higher rate than other employee attributes.. _(requirements: REQ-018, REQ-019, REQ-020, REQ-021, REQ-022, REQ-086)_
- **sat_business_entity_employee_hierarchy** — on hub_business_entity; payload: OrganizationNode, OrganizationLevel. Employee position and level in the corporate hierarchy, historised by observing changes. Source table: Employee. Split rationale: Hierarchy position changes independently of other employee attributes.. _(requirements: REQ-023, REQ-024, REQ-025, REQ-026, REQ-027, REQ-028)_
- **sat_business_entity_employee_pay** — on hub_business_entity; payload: Rate, PayFrequency, ModifiedDate. Employee pay rate history by effective rate change date. Multi-active satellite, child dependent key: RateChangeDate. Source table: EmployeePayHistory. Split rationale: Separate source relation at finer grain (one row per rate change); EmployeePayHistory is declared as a feed of hub_business_entity.. _(requirements: REQ-053, REQ-054, REQ-055, REQ-056, REQ-057, REQ-058, REQ-059, REQ-060, REQ-062, REQ-076)_
- **sat_department_details** — on hub_department; payload: DepartmentID, GroupName, ModifiedDate. Department descriptive data including group membership and last change date. Source table: Department. _(requirements: REQ-031, REQ-032, REQ-033, REQ-034)_
- **sat_shift_details** — on hub_shift; payload: ShiftID, StartTime, EndTime, ModifiedDate. Shift definition: start and end times, historised as definitions are adjusted. Source table: Shift. _(requirements: REQ-037, REQ-038, REQ-039)_
- **sat_business_entity_department_shift_effectivity** — on link_business_entity_department_shift; payload: StartDate, EndDate. Active period of each department/shift assignment; open end date marks the current assignment. Effectivity satellite. Source table: EmployeeDepartmentHistory. _(requirements: REQ-041, REQ-042, REQ-043, REQ-044, REQ-048, REQ-049, REQ-050, REQ-052)_
- **sat_job_candidate_details** — on hub_job_candidate; payload: Resume, ModifiedDate. Candidate résumé document and last-updated timestamp. Source table: JobCandidate. _(requirements: REQ-066, REQ-067, REQ-072, REQ-074)_

### Hub keys decided before modelling (2)

- **Department** — key `Name`: the requirements name it and the catalogue declares it unique; the requirements' first choice was `Name` (0.72); primary key `DepartmentID`.
- **Shift** — key `Name`: the requirements name it and the catalogue declares it unique; the requirements' first choice was `Name` (0.65); primary key `ShiftID`.

### Source mappings (30)

Where each modelled concept's values come from (ADR-0008). The category is the deterministic confidence tier; `accepted` / `overridden` mark a human decision, `proposed` still awaits one.

- `Name` → `Department`.`Name` — exact_name, accepted
- `Name` → `Shift`.`Name` — exact_name, accepted
- `JobCandidateID` → `JobCandidate`.`JobCandidateID` — exact_name, accepted
- `JobTitle` → `Employee`.`JobTitle` — exact_name, accepted
- `HireDate` → `Employee`.`HireDate` — exact_name, accepted
- `SalariedFlag` → `Employee`.`SalariedFlag` — exact_name, accepted
- `CurrentFlag` → `Employee`.`CurrentFlag` — exact_name, accepted
- `LoginID` → `Employee`.`LoginID` — exact_name, accepted
- `ModifiedDate` → `Employee`.`ModifiedDate` — exact_name, accepted
- `NationalIDNumber` → `Employee`.`NationalIDNumber` — exact_name, accepted
- `BirthDate` → `Employee`.`BirthDate` — exact_name, accepted
- `Gender` → `Employee`.`Gender` — exact_name, accepted
- `MaritalStatus` → `Employee`.`MaritalStatus` — exact_name, accepted
- `VacationHours` → `Employee`.`VacationHours` — exact_name, accepted
- `SickLeaveHours` → `Employee`.`SickLeaveHours` — exact_name, accepted
- `OrganizationNode` → `Employee`.`OrganizationNode` — exact_name, accepted
- `OrganizationLevel` → `Employee`.`OrganizationLevel` — exact_name, accepted
- `Rate` → `EmployeePayHistory`.`Rate` — exact_name, accepted
- `PayFrequency` → `EmployeePayHistory`.`PayFrequency` — exact_name, accepted
- `DepartmentID` → `Department`.`DepartmentID` — exact_name, accepted
- `GroupName` → `Department`.`GroupName` — exact_name, accepted
- `ModifiedDate` → `Department`.`ModifiedDate` — exact_name, accepted
- `ShiftID` → `Shift`.`ShiftID` — exact_name, accepted
- `StartTime` → `Shift`.`StartTime` — exact_name, accepted
- `EndTime` → `Shift`.`EndTime` — exact_name, accepted
- `ModifiedDate` → `Shift`.`ModifiedDate` — exact_name, accepted
- `StartDate` → `EmployeeDepartmentHistory`.`StartDate` — exact_name, accepted
- `EndDate` → `EmployeeDepartmentHistory`.`EndDate` — exact_name, accepted
- `Resume` → `JobCandidate`.`Resume` — exact_name, accepted
- `ModifiedDate` → `JobCandidate`.`ModifiedDate` — exact_name, accepted

## Extends

This is an EXTENSION of an existing vault (`demo/workbench-adventureworks/adventureworks/runs/20261130T013017969730Z`) carrying 7 hub(s), 5 link(s) and 17 satellite(s). Those constructs are unchanged by this run and are deliberately not re-listed below — this record documents the delta only.

28 construct(s) were left untouched and 1 were extended; see `extension-diff.md` for the per-construct detail, including which generated files changed content.


## Alternatives considered

The automated modeler did not record alternative designs. Reviewers should consider whether any object modelled as a hub is better expressed as a link (or vice versa), and whether the satellite splits match the true rate of change of the attributes.

## Consequences

- Positive: every construct is traceable to the specific requirements listed above.
- Neutral: status is Proposed — a human must review and accept this model.

## References

- Source requirement document(s): demo/workbench-adventureworks/adventureworks/inputs/hr_requirements.md
- Generated dbt models: 43 raw-vault model(s) + 60 staging model(s) (see `state.artifacts`)
