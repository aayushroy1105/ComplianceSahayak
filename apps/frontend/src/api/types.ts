export interface OfficerProfile {
  id: string;
  badge_number: string | null;
  department: string | null;
  jurisdiction: string | null;
}

export interface UserResponse {
  id: string;
  email: string;
  name: string;
  role: 'USER' | 'OFFICER' | 'ADMIN';
  created_at: string;
  officer_profile: OfficerProfile | null;
}

export interface SessionLogin {
  session_id: string;
  expires_in: number;
  user: UserResponse;
}

export interface ApiError {
  detail?: string;
  message?: string;
}

export interface InspectionCreateRequest {
  latitude?: number | null;
  longitude?: number | null;
  location_text?: string | null;
  inspection_date?: string | null;
  officer_notes?: string | null;
  product_id?: string | null;
  manufacturer_id?: string | null;
}

export interface InspectionImageResponse {
  id: string;
  image_type: string;
  original_filename: string | null;
  mime_type: string;
  file_size: number;
  uploaded_at: string;
  added_revision?: number | null;
  archived_revision?: number | null;
  uploaded_by?: string | null;
}

export interface DeclarationResponse {
  id: string;
  field_name: string;
  raw_value: string | null;
  normalized_value: string | number | null;
  normalized_unit: string | null;
  confidence: number;
  extraction_status: string;
  bounding_box: number[] | null;
  source_image_id?: string | null;
}

export interface CorrectiveActionResponse {
  id: string;
  violation_reference: string;
  action_text: string;
  status: string;
}

export interface ViolationResponse {
  id: string;
  violation_code: string;
  rule_id: string;
  rule_version: string | null;
  severity: string | null;
  description: string;
  confidence: number | null;
  evidence_references: string[];
  status: string;
  corrective_actions?: CorrectiveActionResponse[];
}

export interface EvidenceResponse {
  id: string;
  evidence_id_ai: string;
  evidence_type: string;
  ocr_text: string | null;
  bounding_box: number[] | null;
  image_id?: string | null;
  declaration_reference: string | null;
  rule_id: string | null;
  description: string | null;
}

export interface InspectionCreateResponse {
  id: string;
  inspection_code: string;
  processing_status: string;
  compliance_status: string | null;
  assessment_state: 'PENDING' | 'CURRENT' | 'STALE' | 'LEGACY';
  review_status: string;
  image: InspectionImageResponse | null;
  latitude: number | null;
  longitude: number | null;
  location_text: string | null;
  created_at: string;
}

export interface InspectionDetailResponse {
  id: string;
  officer_id: string | null;
  inspection_code: string;
  processing_status: string;
  compliance_status: string | null;
  assessment_state: 'PENDING' | 'CURRENT' | 'STALE' | 'LEGACY';
  review_status: string;
  review_required: boolean | null;
  review_reason: string | null;
  latitude: number | null;
  longitude: number | null;
  location_text: string | null;
  inspection_date: string | null;
  created_at: string;
  updated_at: string;
  product_name_ai?: string | null;
  product_category_ai?: string | null;
  signals?: string[] | null;
  classification_method?: string | null;
  images: InspectionImageResponse[];
  archived_images: InspectionImageResponse[];
  declarations: DeclarationResponse[];
  violations: ViolationResponse[];
  evidence: EvidenceResponse[];
}

export interface WorkflowCounts {
  total: number;
  states: Record<string, number>;
  assessments: Record<string, number>;
  decisions: Record<string, number>;
  dossiers_with_history: number;
}

export interface Pagination {
  page: number;
  page_size: number;
  total_items: number;
  total_pages: number;
}

export interface DecisionSummary {
  current_officer_decision?: string | null;
  historical_officer_decisions?: number;
}

export interface InspectionListItem extends DecisionSummary {
  id: string;
  can_delete?: boolean;
  inspection_code: string;
  processing_status: string;
  compliance_status: string | null;
  assessment_state: 'PENDING' | 'CURRENT' | 'STALE' | 'LEGACY';
  review_status: string;
  product_name_ai?: string | null;
  product_category_ai?: string | null;
  signals?: string[] | null;
  classification_method?: string | null;
  manufacturer_name?: string | null;
  manufacturer_source?: string | null;
  violation_count: number;
  latitude: number | null;
  longitude: number | null;
  location_text: string | null;
  inspection_date: string | null;
  created_at: string;
}

export interface InspectionListResponse {
  items: InspectionListItem[];
  pagination: Pagination;
}

export interface LocationMarker extends DecisionSummary {
  inspection_id: string;
  latitude: number;
  longitude: number;
  inspection_date: string | null;
  manufacturer: string | null;
  manufacturer_source?: string | null;
  inspection_code?: string | null;
  product_name_ai?: string | null;
  compliance_status: string | null;
  assessment_state: 'PENDING' | 'CURRENT' | 'STALE' | 'LEGACY';
  processing_status: string;
}

export interface LocationMarkersResponse {
  items: LocationMarker[];
  pagination: Pagination;
}

export interface ProductResponse {
  id: string;
  product_name: string;
  category: string | null;
  created_at: string;
}

export interface ManufacturerResponse {
  id: string;
  name: string;
  normalized_name: string;
  created_at: string;
  updated_at: string;
}

export interface ManufacturerListResponse {
  items: ManufacturerResponse[];
  pagination: Pagination;
}

export interface ManufacturerDetailResponse {
  id: string;
  name: string;
  normalized_name: string;
  created_at: string;
  updated_at: string;
  products: ProductResponse[];
}

export interface ManufacturerHistoryItem extends DecisionSummary {
  id: string;
  inspection_code: string;
  inspection_date: string | null;
  processing_status: string;
  compliance_status: string | null;
  assessment_state: 'PENDING' | 'CURRENT' | 'STALE' | 'LEGACY';
  product_name_ai: string | null;
  violation_count: number;
  created_at: string;
}

export interface ManufacturerHistoryResponse {
  items: ManufacturerHistoryItem[];
  pagination: Pagination;
}

export interface ManufacturerAnalytics {
  manufacturer_id: string;
  manufacturer_name: string;
  total_inspections: number;
  total_violations: number;
  repeat_violation_count: number;
  top_violation_codes: string[];
  latest_inspection: string | null;
  confirmed_violations: number;
  assessed_inspections: number;
  unassessed_inspections: number;
  inconclusive_inspections: number;
  pending_inspections: number;
  stale_inspections: number;
  legacy_inspections: number;
  inspections_with_current_decision: number;
  inspections_with_historical_decisions: number;
  assessment_coverage: number;
}

export interface AnalyticsRepeatOffendersResponse {
  offenders: ManufacturerAnalytics[];
}

export interface ReportResponse {
  id: string;
  inspection_id: string;
  report_path: string;
  report_type: string;
  version: number;
  generated_by: string | null;
  generated_at: string;
}
