# AuditFlow AI — Architecture & Rule Catalogue

## Database ER Overview
```mermaid
erDiagram
  organizations ||--o{ organization_memberships : has
  users ||--o{ organization_memberships : belongs_to
  organizations ||--o{ shipments : owns
  shipments ||--o{ documents : contains
  documents ||--o{ document_versions : versions
  document_versions ||--o{ document_pages : pages
  document_versions ||--o{ extracted_fields : fields
  shipments ||--o{ verification_runs : runs
  verification_runs ||--o{ rule_results : produces
  verification_runs ||--o{ findings : raises
  findings ||--o{ finding_evidence : backed_by
  findings ||--o{ review_decisions : reviewed_via
```

## Rule Catalogue (R1–R10)
| Code | Rule Name | Kind | Default Severity |
|---|---|---|---|
| R1 | Document Completeness | Internal Consistency | High |
| R2 | Country-of-Origin Consistency | Internal Consistency | High |
| R3 | Quantity Reconciliation | Internal Consistency | Critical |
| R4 | Weight Reconciliation | Internal Consistency | High |
| R5 | Certificate Date and Validity | Internal Consistency | High |
| R6 | HS Code Presence and Format | Regulatory Format | Medium |
| R7 | Product Description Consistency | Internal Consistency | Medium |
| R8 | Party Consistency | Internal Consistency | High |
| R9 | Container & Transport ID Consistency | Internal Consistency | Medium |
| R10 | Date Chronology | Internal Consistency | Low |
