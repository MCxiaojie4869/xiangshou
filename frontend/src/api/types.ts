export type ExpiryStatus = "SAFE" | "WARNING" | "URGENT" | "EXPIRED" | "EMPTY";
export type ActionType = "IN" | "OUT_FEFO" | "OPEN" | "DISCARD";
export type TargetGroup = "成人通用" | "儿童专用" | "老人慢病";
export type PhotoPinColor = "red" | "amber" | "teal" | "blue";

export interface PhotoAnnotationItem {
  id: string;
  x: number;
  y: number;
  label: string;
  color: PhotoPinColor | string;
  scale?: number;
}

export interface MedicinePhotoUpdatePayload {
  image_base64?: string | null;
  image_url?: string | null;
  clear_photo?: boolean;
  photo_annotations?: PhotoAnnotationItem[] | null;
}

export interface FamilyBrief {
  id: number;
  name: string;
  invite_code: string;
}

export interface UserOut {
  id: number;
  username: string;
  nickname: string;
  avatar_url: string | null;
  phone_masked: string | null;
  email_masked: string | null;
  phone_bound: boolean;
  email_bound: boolean;
  gender: string | null;
  birth_date: string | null;
  relation_label: string | null;
  bio: string | null;
  family_id: number;
  role: "admin" | "member" | string;
  last_login_at: string | null;
  created_at: string;
  family: FamilyBrief;
}

export interface TokenResponse {
  access_token: string;
  refresh_token: string;
  expires_in: number;
  token_type: string;
  user: UserOut;
}

export interface CaptchaResponse {
  captcha_id: string;
  image_base64: string;
  expires_in: number;
}

export interface RegisterPayload {
  phone: string;
  password: string;
  username?: string;
  nickname?: string;
  email?: string;
  relation_label?: string;
  captcha_id?: string;
  captcha_code?: string;
}

export interface LoginPayload {
  username: string;
  password: string;
  captcha_id?: string;
  captcha_code?: string;
}

export interface SendCodePayload {
  target: string;
  purpose: "login" | "reset_password" | "bind_contact";
  captcha_id?: string;
  captcha_code?: string;
}

export interface SendCodeResponse {
  message: string;
  target_masked: string;
  expires_in: number;
  dev_code: string | null;
}

export interface LoginCodePayload {
  target: string;
  code: string;
}

export interface ResetPasswordPayload {
  target: string;
  code: string;
  new_password: string;
}

export interface BindContactPayload {
  contact_type: "phone" | "email";
  target: string;
  code: string;
}

export interface LoginLogOut {
  id: number;
  login_method: string;
  client_type: string;
  ip_address: string | null;
  success: boolean;
  detail: string | null;
  created_at: string;
}

export interface UpdateProfilePayload {
  nickname?: string;
  avatar_url?: string | null;
  gender?: string | null;
  birth_date?: string | null;
  relation_label?: string | null;
  bio?: string | null;
}

export interface HealthProfileOut {
  id: number;
  family_id: number;
  user_id: number | null;
  name: string;
  relation: string;
  gender: string | null;
  birth_date: string | null;
  age_group: TargetGroup | string;
  allergies: string[];
  chronic_conditions: string[];
  special_status: string | null;
  notes: string | null;
  is_managed: boolean;
  created_at: string;
  updated_at: string;
}

export interface HealthProfileCreatePayload {
  name: string;
  relation: string;
  gender?: string | null;
  birth_date?: string | null;
  age_group: TargetGroup;
  allergies: string[];
  chronic_conditions: string[];
  special_status?: string | null;
  notes?: string | null;
}

export interface HealthProfileUpdatePayload {
  name?: string;
  relation?: string;
  gender?: string | null;
  birth_date?: string | null;
  age_group?: TargetGroup;
  allergies?: string[];
  chronic_conditions?: string[];
  special_status?: string | null;
  notes?: string | null;
}

export interface ChangePasswordPayload {
  old_password: string;
  new_password: string;
}

export interface LeaveFamilyPayload {
  new_family_name?: string;
}

export interface TransferAdminPayload {
  target_user_id: number;
}

export interface FamilyMemberOut {
  id: number;
  username: string;
  nickname: string;
  avatar_url: string | null;
  role: "admin" | "member" | string;
  created_at: string;
}

export interface FamilyDetailOut {
  id: number;
  name: string;
  invite_code: string;
  created_at: string;
  members: FamilyMemberOut[];
}

export interface JoinFamilyPayload {
  invite_code: string;
}

export interface UpdateFamilyPayload {
  name: string;
}

export interface BatchCreatePayload {
  qty: number;
  unit: string;
  expire_date: string;
  opened_at?: string | null;
  open_shelf_days?: number | null;
  note?: string | null;
}

export interface BatchUpdatePayload {
  qty?: number;
  unit?: string;
  expire_date?: string;
  opened_at?: string | null;
  open_shelf_days?: number | null;
}

export interface BatchOpenPayload {
  opened_at?: string | null;
  open_shelf_days: number;
  note?: string | null;
}

export interface BatchDiscardPayload {
  note?: string | null;
}

export interface BatchOut {
  id: number;
  med_id: number;
  qty: number;
  unit: string;
  expire_date: string;
  opened_at: string | null;
  open_shelf_days: number | null;
  status: ExpiryStatus;
  effective_expire_date: string;
  remaining_days: number;
  created_at: string;
}

export interface MedicineCreatePayload {
  name: string;
  barcode?: string | null;
  approval_number?: string | null;
  category: string;
  location: string;
  target_group: TargetGroup;
  min_stock: number;
  image_url?: string | null;
  photo_annotations?: PhotoAnnotationItem[] | null;
  initial_batch?: BatchCreatePayload | null;
}

export interface MedicineUpdatePayload {
  name?: string;
  barcode?: string | null;
  approval_number?: string | null;
  category?: string;
  location?: string;
  target_group?: TargetGroup;
  min_stock?: number;
  image_url?: string | null;
  photo_annotations?: PhotoAnnotationItem[] | null;
}

export interface MedicineListItem {
  id: number;
  family_id: number;
  name: string;
  barcode: string | null;
  approval_number: string | null;
  category: string;
  location: string;
  target_group: TargetGroup;
  min_stock: number;
  image_url?: string | null;
  photo_annotations?: PhotoAnnotationItem[];
  has_leaflet_summary?: boolean;
  created_at: string;
  available_qty: number;
  total_qty: number;
  unit: string | null;
  batch_count: number;
  expired_batch_count: number;
  nearest_expire_date: string | null;
  nearest_remaining_days: number | null;
  status: ExpiryStatus;
  is_low_stock: boolean;
}

export interface LeafletSummaryOut {
  indications: string;
  dosage: string;
  contraindications: string;
  storage: string;
  updated_at?: string | null;
}

export interface MedicineDetailOut {
  id: number;
  family_id: number;
  name: string;
  barcode: string | null;
  approval_number: string | null;
  category: string;
  location: string;
  target_group: TargetGroup;
  min_stock: number;
  image_url?: string | null;
  photo_annotations?: PhotoAnnotationItem[];
  has_leaflet_summary?: boolean;
  created_at: string;
  available_qty: number;
  total_qty: number;
  unit: string | null;
  is_low_stock: boolean;
  status: ExpiryStatus;
  leaflet_summary?: LeafletSummaryOut | null;
  batches: BatchOut[];
}

export interface RestockItemOut {
  id: number;
  name: string;
  category: string;
  location: string;
  target_group: TargetGroup;
  min_stock: number;
  available_qty: number;
  unit: string | null;
  shortage: number;
  expired_batch_count: number;
  image_url?: string | null;
  photo_annotations?: PhotoAnnotationItem[];
}

export interface DashboardStatsOut {
  total_medicines: number;
  active_batches: number;
  safe_count: number;
  warning_count: number;
  urgent_count: number;
  expired_count: number;
  low_stock_count: number;
  categories: string[];
  locations: string[];
}

export interface TakeMedicinePayload {
  amount: number;
  note?: string | null;
  patient_profile_id?: number | null;
}

export interface TakeDeductionItem {
  batch_id: number;
  deducted: number;
  remaining_qty: number;
  unit: string;
  expire_date: string;
  effective_expire_date: string;
  status: ExpiryStatus;
}

export interface TakeMedicineResponse {
  medicine_id: number;
  medicine_name: string;
  requested_amount: number;
  total_deducted: number;
  remaining_available_qty: number;
  patient_name?: string | null;
  deductions: TakeDeductionItem[];
}

export interface UsageLogOut {
  id: number;
  family_id: number;
  batch_id: number | null;
  med_id: number | null;
  medicine_name: string | null;
  unit: string | null;
  user_id: number;
  user_nickname: string;
  patient_name?: string | null;
  action_type: ActionType;
  delta: number;
  note: string | null;
  created_at: string;
}

export interface UsageLogListResponse {
  total: number;
  items: UsageLogOut[];
}

export interface CatalogCandidateOut {
  id: number;
  name: string;
  aliases: string[];
  barcode: string | null;
  approval_number: string | null;
  category: string;
  target_group: TargetGroup;
  default_unit: string;
  default_open_shelf_days: number | null;
  source: string;
  score: number;
  match_type: string;
}

export interface BarcodeLookupResponse {
  found: boolean;
  source: "FAMILY" | "CATALOG" | "API_CACHE" | "NOT_FOUND";
  barcode: string;
  matched_medicine_id: number | null;
  name: string | null;
  approval_number: string | null;
  category: string | null;
  location: string | null;
  target_group: TargetGroup | null;
  min_stock: number | null;
  default_unit: string | null;
  default_open_shelf_days: number | null;
  candidates: CatalogCandidateOut[];
}

export type ConfidenceLevel = "high" | "medium" | "low";

export interface RecognizeFieldOut<T = string | number | null> {
  value: T;
  confidence: ConfidenceLevel;
  verified_by_catalog: boolean;
}

export interface RecognizeFieldsOut {
  name: RecognizeFieldOut<string | null>;
  barcode: RecognizeFieldOut<string | null>;
  approval_number: RecognizeFieldOut<string | null>;
  category: RecognizeFieldOut<string | null>;
  target_group: RecognizeFieldOut<TargetGroup>;
  unit: RecognizeFieldOut<string>;
  open_shelf_days: RecognizeFieldOut<number | null>;
  expire_date: RecognizeFieldOut<string | null>;
  qty: RecognizeFieldOut<number>;
}

export interface RecognizeBoxResponse {
  mode: string;
  stages: string[];
  raw_ocr_text: string;
  matched_family_medicine_id: number | null;
  matched_family_location: string | null;
  matched_family_min_stock: number | null;
  fields: RecognizeFieldsOut;
  candidates: CatalogCandidateOut[];
  warnings: string[];
}

export interface RecognizeConfigOut {
  mode: string;
  qwen_configured: boolean;
  deepseek_configured: boolean;
  barcode_api_configured: boolean;
}

export interface SchedulerStatusOut {
  running: boolean;
  schedule: string;
  next_run_time: string | null;
  last_run_at: string | null;
}

export interface ExpiryRefreshResponse {
  scanned_batches: number;
  updated_batches: number;
  status_summary: Record<string, number>;
  refreshed_at: string;
  next_run_time: string | null;
}

export interface AiChatMessage {
  role: "user" | "assistant";
  content: string;
}

export interface AiChatRequest {
  question: string;
  patient_profile_id?: number | null;
  history?: AiChatMessage[];
}

export interface AiReferencedMedicine {
  id: number;
  name: string;
  category: string;
  location: string;
  target_group: string;
  available_qty: number;
  unit: string | null;
  nearest_expire_date: string | null;
  status: ExpiryStatus | string;
}

export interface AiChatResponse {
  answer: string;
  referenced_medicines: AiReferencedMedicine[];
  safety_alerts: string[];
  need_doctor: boolean;
  mode: string;
  disclaimer: string;
}

export interface AiSafetyCheckRequest {
  medicine_ids: number[];
  patient_profile_id?: number | null;
}

export interface AiSafetyFinding {
  severity: "danger" | "warning" | "info";
  title: string;
  detail: string;
}

export interface AiSafetyCheckResponse {
  risk_level: "safe" | "caution" | "danger";
  summary: string;
  findings: AiSafetyFinding[];
  checked_medicines: string[];
  patient_name: string | null;
  mode: string;
  disclaimer: string;
}

export interface AiReadLeafletRequest {
  image_base64?: string | null;
  medicine_id?: number | null;
  medicine_name?: string | null;
  save_to_medicine?: boolean;
  mock_sample?: string | null;
}

export interface AiLeafletStructured {
  indications: string;
  dosage: string;
  contraindications: string;
  storage: string;
  updated_at: string;
}

export interface AiReadLeafletResponse {
  medicine_name: string;
  raw_ocr_text: string;
  summary: AiLeafletStructured;
  saved_to_medicine: boolean;
  mode: string;
  disclaimer: string;
}

export interface AiCabinetReportResponse {
  health_score: number;
  headline: string;
  highlights: string[];
  action_items: string[];
  restock_suggestions: string[];
  mode: string;
  disclaimer: string;
  generated_at: string;
}

export type AiAgentActionType =
  | "add_medicine_or_batch"
  | "take_medicine_fefo"
  | "move_medicine_location"
  | "mark_batch_opened";

export interface AiAgentToolTrace {
  tool_name: string;
  label: string;
  summary: string;
  kind: "read" | "action" | "vision";
}

export interface AiAgentNavLink {
  title: string;
  subtitle: string;
  url: string;
  nav_type: "navigateTo" | "reLaunch";
}

export interface AiAgentPendingAction {
  action_id: string;
  action_type: AiAgentActionType;
  title: string;
  summary: string;
  payload: Record<string, unknown>;
  missing_fields: string[];
  warnings: string[];
  risk_level: "normal" | "caution" | "danger";
}

export interface AiAgentTurnRequest {
  message?: string;
  image_base64?: string | null;
  images_base64?: string[] | null;
  patient_profile_id?: number | null;
  history?: AiChatMessage[];
}

export interface AiAgentTurnResponse {
  answer: string;
  tool_traces: AiAgentToolTrace[];
  referenced_medicines: AiReferencedMedicine[];
  pending_actions: AiAgentPendingAction[];
  nav_links: AiAgentNavLink[];
  safety_alerts: string[];
  need_doctor: boolean;
  mode: string;
  disclaimer: string;
}

export interface AiAgentExecuteRequest {
  action_type: AiAgentActionType;
  payload: Record<string, unknown>;
}

export interface AiAgentExecuteResponse {
  ok: boolean;
  action_type: AiAgentActionType;
  message: string;
  medicine_id: number | null;
  medicine_name: string | null;
  batch_id: number | null;
  detail_summary: string | null;
}

export interface MedicationPlanOut {
  id: number;
  family_id: number;
  med_id: number;
  medicine_name: string;
  medicine_category?: string;
  medicine_location: string;
  medicine_available_qty: number;
  medicine_unit: string | null;
  medicine_image_url?: string | null;
  medicine_photo_annotations?: PhotoAnnotationItem[];
  patient_profile_id: number | null;
  patient_name: string | null;
  title: string;
  dose_amount: number;
  dose_unit: string;
  time_slot: string;
  frequency: string;
  note: string | null;
  is_active: boolean;
  ownership_type: "self" | "managed" | "other_member" | "unassigned";
  can_checkin: boolean;
  can_manage: boolean;
  checkin_hint: string | null;
  checked_in_today: boolean;
  checked_in_at: string | null;
  checked_in_by_name: string | null;
  streak_days: number;
  created_at: string;
}

export interface TodayPlansSummaryOut {
  today: string;
  total_active: number;
  completed_count: number;
  pending_count: number;
  actionable_total: number;
  actionable_completed: number;
  actionable_pending: number;
  plans: MedicationPlanOut[];
}

export interface MedicationPlanCreatePayload {
  med_id: number;
  patient_profile_id?: number | null;
  title?: string | null;
  dose_amount: number;
  dose_unit?: string | null;
  time_slot?: string;
  frequency?: string;
  note?: string | null;
}

export interface MedicationPlanUpdatePayload {
  title?: string;
  patient_profile_id?: number | null;
  dose_amount?: number;
  dose_unit?: string;
  time_slot?: string;
  frequency?: string;
  note?: string | null;
  is_active?: boolean;
}

export interface MedicationPlanCheckinPayload {
  deduct_stock?: boolean;
  note?: string | null;
}

export interface MedicationPlanCheckinResponse {
  plan: MedicationPlanOut;
  checkin_date: string;
  deducted_amount: number;
  remaining_available_qty: number | null;
  deductions: TakeMedicineResponse["deductions"];
  message: string;
}

export interface EmergencyPlanItem {
  plan_id: number;
  med_id: number;
  medicine_name: string;
  category: string;
  image_url?: string | null;
  dose_amount: number;
  dose_unit: string;
  time_slot: string;
  frequency: string;
  note: string | null;
  checked_in_today: boolean;
}

export interface EmergencyRecentIntakeItem {
  log_id: number;
  med_id: number | null;
  medicine_name: string;
  category: string | null;
  image_url?: string | null;
  amount: number;
  unit: string;
  note: string | null;
  taken_at: string;
}

export interface EmergencyCardOut {
  generated_at: string;
  family_name: string;
  profile: HealthProfileOut;
  age_years: number | null;
  active_plans: EmergencyPlanItem[];
  recent_intakes_7d: EmergencyRecentIntakeItem[];
  copy_text: string;
}

export interface ExpiryTimelineItem {
  batch_id: number;
  med_id: number;
  medicine_name: string;
  category: string;
  location: string;
  qty: number;
  unit: string;
  effective_expire_date: string;
  remaining_days: number;
  status: ExpiryStatus | string;
  is_opened: boolean;
}

export interface ExpiryTimelineBucket {
  key: string;
  title: string;
  tone: "expired" | "urgent" | "warning" | "safe" | string;
  count: number;
  items: ExpiryTimelineItem[];
}

export interface CategoryStatItem {
  category: string;
  medicine_count: number;
  available_batch_count: number;
  share_pct: number;
}

export interface LocationStatItem {
  location: string;
  medicine_count: number;
  share_pct: number;
}

export interface DailyAdherenceItem {
  date_str: string;
  label: string;
  completed: number;
  scheduled: number;
  rate_pct: number;
}

export interface CabinetAnalyticsOut {
  generated_at: string;
  health_score: number;
  total_medicines: number;
  active_batches: number;
  safe_count: number;
  warning_count: number;
  urgent_count: number;
  expired_count: number;
  low_stock_count: number;
  opened_batch_count: number;
  photo_covered_count: number;
  timeline_buckets: ExpiryTimelineBucket[];
  category_stats: CategoryStatItem[];
  location_stats: LocationStatItem[];
  adherence_7d_rate: number;
  adherence_7d_completed: number;
  adherence_7d_scheduled: number;
  adherence_7d: DailyAdherenceItem[];
}

export interface SystemStatusOut {
  warning_days: number;
  urgent_days: number;
  ai_mode: "real" | "mock" | string;
  ai_pipeline_label: string;
  vision_model: string;
  reasoning_model: string;
  catalog_count: number;
  family_medicine_count: number;
  family_photo_count: number;
  scheduler_running: boolean;
  scheduler_schedule: string;
  scheduler_next_run_time: string | null;
  scheduler_last_run_at: string | null;
  app_version: string;
}

export interface LocationPhotoOut {
  id: number;
  location_name: string;
  image_url: string;
  note: string | null;
  updated_at: string;
}

export interface LocationPhotoUpsertPayload {
  location_name: string;
  image_base64?: string | null;
  note?: string | null;
}

export interface ExpiredBatchItemOut {
  batch_id: number;
  med_id: number;
  medicine_name: string;
  category: string;
  location: string;
  image_url: string | null;
  qty: number;
  unit: string;
  effective_expire_date: string;
  expired_days: number;
  is_opened: boolean;
}

export interface BatchBulkDiscardPayload {
  batch_ids: number[];
  note?: string | null;
}

export interface BatchBulkDiscardResponse {
  discarded_count: number;
  discarded_batch_ids: number[];
  skipped_count: number;
  message: string;
}
