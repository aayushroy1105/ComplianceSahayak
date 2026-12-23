interface OfficerProfile {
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

interface CorrectiveActionResponse {
  id: string;
  violation_reference: string;
  action_text: string;
  status: string;
}

interface ViolationResponse {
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

interface Pagination {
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
