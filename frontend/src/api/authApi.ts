import { apiClient } from "./client";
import {
  AuthMeResponse,
  AuthTokenResponse,
  BranchDirectoryResponse,
  LoginPayload,
  SignupPayload,
} from "../types/auth";

export async function loginUser(payload: LoginPayload): Promise<AuthTokenResponse> {
  const { data } = await apiClient.post<AuthTokenResponse>("/api/auth/login", payload);
  return data;
}

export async function signupUser(payload: SignupPayload): Promise<AuthTokenResponse> {
  const { data } = await apiClient.post<AuthTokenResponse>("/api/auth/signup", payload);
  return data;
}

export async function fetchAuthMe(): Promise<AuthMeResponse> {
  const { data } = await apiClient.get<AuthMeResponse>("/api/auth/me");
  return data;
}

export async function fetchAvailableBranches(): Promise<BranchDirectoryResponse> {
  const { data } = await apiClient.get<BranchDirectoryResponse>("/api/samples/branches");
  return data;
}
