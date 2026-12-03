export type UserRole =
  | "admin"
  | "regional_manager"
  | "branch_manager"
  | "analyst";

export interface BranchAccessScope {
  scope_mode: "all" | "region" | "branch";
  assigned_branch_id: string | null;
  assigned_branch_name: string | null;
  assigned_city: string | null;
  assigned_region: string | null;
  allowed_branch_ids: string[] | null;
  can_upload: boolean;
  can_rollback: boolean;
  read_only: boolean;
}

export interface UserProfile {
  user_id: string;
  full_name: string;
  email: string;
  role: UserRole;
  assigned_branch_id: string | null;
  assigned_branch_name: string | null;
  is_active: boolean;
  created_at: string;
  branch_scope: BranchAccessScope;
}

export interface AuthTokenResponse {
  access_token: string;
  token_type: "bearer";
  expires_in_minutes: number;
  user: UserProfile;
}

export interface AuthMeResponse {
  user: UserProfile;
  branch_scope: BranchAccessScope;
}

export interface LoginPayload {
  email: string;
  password: string;
}

export interface SignupPayload {
  full_name: string;
  email: string;
  password: string;
  role?: UserRole;
  assigned_branch_id?: string | null;
}

export interface BranchDirectoryItem {
  branch_id: string;
  branch_name: string;
  city: string;
  region: string;
  store_format: string;
}

export interface BranchDirectoryResponse {
  branches: BranchDirectoryItem[];
}
