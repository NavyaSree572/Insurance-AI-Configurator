export interface SourceReference {
  document: string;
  page: number;
  quote: string;
}

export interface CoverageConfig {
  coverage_id: string;
  coverage_name: string;
  mandatory: boolean;
  enabled: boolean;
  limit: number | null;
  deductible: number | null;
  premium: number | null;
  is_system_proposal: boolean;
  assumption_note: string | null;
  source_reference: SourceReference | null;
}

export interface PolicyRule {
  rule_id: string;
  category: 'eligibility' | 'exclusion' | 'business_rule';
  description: string;
  is_system_proposal: boolean;
  source_reference: SourceReference | null;
}

export interface PolicyConfiguration {
  product_id: string;
  product_name: string;
  product_type: string;
  version: string;
  coverages: CoverageConfig[];
  eligibility_rules: PolicyRule[];
  exclusions: PolicyRule[];
  business_rules: PolicyRule[];
  missing_information: string[];
  validation_status: 'pending_review' | 'valid' | 'failed';
  approval_status: 'pending' | 'approved' | 'rejected';
}

export interface ValidationIssue {
  field: string;
  code: string;
  message: string;
}

export interface ValidationReport {
  is_valid: boolean;
  errors: ValidationIssue[];
  warnings: ValidationIssue[];
  requires_human_approval: boolean;
  approval_reasons: string[];
}

export interface AgentTrace {
  timestamp?: string;
  agent: string;
  status: string;
  summary: string;
  details?: unknown;
}

export interface ConfigurationSummary {
  id: number;
  thread_id: string;
  document_name: string;
  product_id: string;
  product_name: string;
  product_type: string;
  version: string;
  validation_status: string;
  approval_status: string;
  review_reasons: string[];
  has_json_export: boolean;
  has_pdf_export: boolean;
  created_at: string | null;
}

export interface ConfigurationDetail extends ConfigurationSummary {
  policy_configuration: PolicyConfiguration;
  validation_report: ValidationReport;
  traces: AgentTrace[];
  export_json_path: string | null;
  export_pdf_path: string | null;
}

export interface DocumentItem {
  id: number;
  filename: string;
  total_pages: number;
  chunks_indexed: number;
  status: string;
  uploaded_at: string | null;
}

export interface AuditLogItem {
  id: number;
  thread_id: string;
  product_id: string;
  version: string;
  action: string;
  reviewer: string;
  notes: string | null;
  changes: { field: string; before: unknown; after: unknown }[];
  timestamp: string | null;
}

export interface DashboardMetrics {
  total_products: number;
  documents_processed: number;
  configurations_generated: number;
  pending_approvals: number;
  validation_failures: number;
  recent_activity: AuditLogItem[];
}