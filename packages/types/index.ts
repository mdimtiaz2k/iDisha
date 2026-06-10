export type UUID = string;
export type ISODateString = string;

export enum UserRole {
  PLATFORM_ADMIN = "platform_admin",
  SCHOOL_ADMIN = "school_admin",
  COUNSELOR = "counselor",
  STUDENT = "student",
  PARENT = "parent",
}

export enum Language {
  EN = "en",
  HI = "hi",
}

export enum Board {
  CBSE = "CBSE",
  ICSE = "ICSE",
  RBSE = "RBSE",
  MSBSHSE = "MSBSHSE",
  TN_STATE = "TN_STATE",
  UP_STATE = "UP_STATE",
  OTHER = "OTHER",
}

export enum SchoolStatus {
  INVITED = "invited",
  ONBOARDING = "onboarding",
  ACTIVE = "active",
  SUSPENDED = "suspended",
}

export enum StudentStream {
  SCIENCE_PCM = "science_pcm",
  SCIENCE_PCB = "science_pcb",
  COMMERCE = "commerce",
  ARTS = "arts",
  VOCATIONAL = "vocational",
  UNDECIDED = "undecided",
}

export enum Gender {
  MALE = "male",
  FEMALE = "female",
  OTHER = "other",
  PREFER_NOT_TO_SAY = "prefer_not_to_say",
}

export enum SESLevel {
  LOW = "low",
  MEDIUM = "medium",
  HIGH = "high",
}

export enum LocationType {
  RURAL = "rural",
  SEMI_URBAN = "semi_urban",
  URBAN = "urban",
}

export enum ProfileStage {
  INVITED = "invited",
  CONSENTED = "consented",
  INTAKE_PARTIAL = "intake_partial",
  INTAKE_COMPLETE = "intake_complete",
  PROFILED = "profiled",
  RECOMMENDED = "recommended",
  REPORT_SENT = "report_sent",
}

export enum IntakeSessionStatus {
  ACTIVE = "active",
  PAUSED = "paused",
  COMPLETE = "complete",
  ABANDONED = "abandoned",
}

export enum RecommendationConfidenceBand {
  HIGH = "high",
  MEDIUM = "medium",
  WATCH = "watch",
  LOW = "low",
}

export interface AuditFields {
  id: UUID;
  created_at: ISODateString;
  updated_at: ISODateString;
}

export interface User extends AuditFields {
  email: string | null;
  phone: string | null;
  name: string;
  role: UserRole;
  school_id: UUID | null;
  is_active: boolean;
  is_verified: boolean;
  hashed_password?: string | null;
  preferred_language: Language;
  school?: School | null;
  student?: Student | null;
}

export interface School extends AuditFields {
  name: string;
  district: string;
  state: string;
  board: Board;
  admin_name: string;
  admin_email: string;
  admin_phone: string;
  invite_token: string | null;
  invite_sent_at: ISODateString | null;
  status: SchoolStatus;
  students_count: number;
  created_by: UUID;
  created_by_user?: User;
  users?: User[];
  students?: Student[];
}

export interface Student extends AuditFields {
  user_id: UUID;
  school_id: UUID;
  class_grade: string;
  board: Board;
  stream: StudentStream | null;
  dob: ISODateString | null;
  gender: Gender | null;
  ses_level: SESLevel | null;
  location_type: LocationType | null;
  parent_name: string | null;
  parent_phone: string | null;
  parent_whatsapp: string | null;
  consent_given: boolean;
  consent_version: string | null;
  consent_timestamp: ISODateString | null;
  onboarding_link_token: string | null;
  link_sent_at: ISODateString | null;
  profile_stage: ProfileStage;
  user?: User;
  school?: School;
  intake_sessions?: IntakeSession[];
  profile?: StudentProfile | null;
  recommendations?: Recommendation[];
}

export interface StudentProfile extends AuditFields {
  student_id: UUID;
  profile_vector: Record<string, unknown>;
  riasec_scores: Record<string, number>;
  big5_scores: Record<string, number>;
  academic_scores: Record<string, number>;
  social_signals: Record<string, unknown> | null;
  confidence_score: number;
  gaps_flagged: string[];
  built_by_agent: string;
  version: number;
  student?: Student;
}

export interface Recommendation extends AuditFields {
  student_id: UUID;
  career_cluster: string;
  path_score: number;
  score_a: number;
  score_b: number;
  score_c: number;
  confidence_band: RecommendationConfidenceBand;
  rank: number;
  sample_roles: string[];
  entry_paths: string[];
  explanation_rule_trace: Record<string, unknown> | null;
  explanation_features: Record<string, unknown> | null;
  explanation_contextual: string | null;
  verified_by_agent_11b: boolean;
  counselor_approved: boolean;
  counselor_notes: string | null;
  student?: Student;
}

export interface IntakeConversationMessage {
  role: "agent" | "student" | "system" | string;
  message: string;
  timestamp?: ISODateString;
  meta?: Record<string, unknown>;
}

export interface IntakeSession extends AuditFields {
  student_id: UUID;
  agent_id: string;
  language: Language;
  status: IntakeSessionStatus;
  conversation_history: IntakeConversationMessage[] | Record<string, unknown>[];
  current_question_index: number;
  collected_data: Record<string, unknown>;
  started_at: ISODateString;
  completed_at: ISODateString | null;
  student?: Student;
}

export interface ApiResponse<T> {
  success: boolean;
  data: T;
  message?: string;
  error?: string;
}

export interface PaginatedResponse<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}
