import React, { useEffect, useState } from "react";
import { Link, Navigate, useNavigate } from "react-router-dom";
import {
  AlertCircle,
  ArrowRight,
  Building2,
  Eye,
  EyeOff,
  Loader2,
  Lock,
  Mail,
  Shield,
  User,
} from "lucide-react";
import { fetchAvailableBranches } from "../api/authApi";
import { extractApiError } from "../api/client";
import { AuthBrandPanel } from "../components/auth/AuthBrandPanel";
import { ThemeToggle } from "../components/common/ThemeToggle";
import { useAuth } from "../contexts/AuthContext";
import { BranchDirectoryItem, UserRole } from "../types/auth";

const ROLE_OPTIONS: Array<{
  value: UserRole;
  label: string;
  description: string;
}> = [
  {
    value: "admin",
    label: "Admin",
    description: "Full portfolio visibility, CSV ingestion, and batch rollback.",
  },
  {
    value: "regional_manager",
    label: "Regional Manager",
    description: "Scoped to all branches in the assigned branch's region.",
  },
  {
    value: "branch_manager",
    label: "Branch Manager",
    description: "Strictly locked to a single assigned supermarket branch.",
  },
  {
    value: "analyst",
    label: "Analyst (Read-Only)",
    description: "Can query all branches, stats, and AI; cannot upload or rollback.",
  },
];

export const SignupPage: React.FC = () => {
  const { isAuthenticated, signup } = useAuth();
  const navigate = useNavigate();

  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [role, setRole] = useState<UserRole>("admin");
  const [assignedBranchId, setAssignedBranchId] = useState("");

  const [branches, setBranches] = useState<BranchDirectoryItem[]>([]);
  const [branchesLoading, setBranchesLoading] = useState(true);

  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    (async () => {
      try {
        const res = await fetchAvailableBranches();
        if (!active) return;
        setBranches(res.branches);
        if (res.branches.length > 0) {
          setAssignedBranchId((prev) => prev || res.branches[0].branch_id);
        }
      } catch {
        // Non-blocking: user can still register as Admin or enter branch ID manually
      } finally {
        if (active) setBranchesLoading(false);
      }
    })();
    return () => {
      active = false;
    };
  }, []);

  if (isAuthenticated) {
    return <Navigate to="/overview" replace />;
  }

  const needsBranchSelector =
    role === "branch_manager" || role === "regional_manager";
  const selectedRoleMeta =
    ROLE_OPTIONS.find((item) => item.value === role) ?? ROLE_OPTIONS[0];

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);

    if (fullName.trim().length < 2) {
      setError("Full name must be at least 2 characters.");
      return;
    }
    if (password.length < 6) {
      setError("Password must be at least 6 characters.");
      return;
    }
    if (role === "branch_manager" && !assignedBranchId.trim()) {
      setError("Please select or enter an assigned branch for Branch Manager.");
      return;
    }

    setSubmitting(true);
    try {
      await signup({
        full_name: fullName.trim(),
        email: email.trim(),
        password,
        role,
        assigned_branch_id: needsBranchSelector
          ? assignedBranchId.trim() || null
          : null,
      });
      navigate("/overview", { replace: true });
    } catch (err) {
      setError(extractApiError(err));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="flex min-h-screen flex-col bg-canvas text-ink-primary lg:flex-row">
      <AuthBrandPanel />

      <main className="flex flex-1 flex-col justify-between px-6 py-8 sm:px-12 lg:px-16">
        <div className="flex items-center justify-between">
          <div className="text-xs font-semibold uppercase tracking-[0.14em] text-ink-secondary">
            INSIGHTX / CREATE ACCOUNT
          </div>
          <ThemeToggle />
        </div>

        <div className="mx-auto my-auto w-full max-w-md py-6">
          <div className="insightx-card rounded-2xl p-7 sm:p-8">
            <div className="mb-5">
              <h2 className="text-2xl font-bold tracking-tight text-ink-primary">
                Create your account
              </h2>
              <p className="mt-1.5 text-sm text-ink-secondary">
                Choose a role and branch scope to test InsightX RBAC permissions.
              </p>
            </div>

            {error && (
              <div
                role="alert"
                className="mb-4 flex items-start gap-2.5 rounded-xl border border-rose-500/30 bg-rose-500/10 px-3.5 py-3 text-xs text-rose-500"
              >
                <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
                <span>{error}</span>
              </div>
            )}

            <form onSubmit={handleSubmit} className="space-y-4">
              <div>
                <label
                  htmlFor="signup-name"
                  className="mb-1.5 block text-xs font-semibold text-ink-primary"
                >
                  Full name
                </label>
                <div className="relative">
                  <User className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-ink-secondary" />
                  <input
                    id="signup-name"
                    type="text"
                    required
                    value={fullName}
                    onChange={(e) => setFullName(e.target.value)}
                    placeholder="Aarav Sharma"
                    className="w-full rounded-xl border border-borderc bg-elevated py-2.5 pl-9 pr-3 text-sm text-ink-primary placeholder:text-ink-secondary focus:border-[#7565F6] focus:outline-none"
                  />
                </div>
              </div>

              <div>
                <label
                  htmlFor="signup-email"
                  className="mb-1.5 block text-xs font-semibold text-ink-primary"
                >
                  Work email
                </label>
                <div className="relative">
                  <Mail className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-ink-secondary" />
                  <input
                    id="signup-email"
                    type="email"
                    autoComplete="email"
                    required
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="aarav@insightx.in"
                    className="w-full rounded-xl border border-borderc bg-elevated py-2.5 pl-9 pr-3 text-sm text-ink-primary placeholder:text-ink-secondary focus:border-[#7565F6] focus:outline-none"
                  />
                </div>
              </div>

              <div>
                <label
                  htmlFor="signup-password"
                  className="mb-1.5 block text-xs font-semibold text-ink-primary"
                >
                  Password
                </label>
                <div className="relative">
                  <Lock className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-ink-secondary" />
                  <input
                    id="signup-password"
                    type={showPassword ? "text" : "password"}
                    autoComplete="new-password"
                    required
                    minLength={6}
                    maxLength={72}
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    placeholder="Minimum 6 characters"
                    className="w-full rounded-xl border border-borderc bg-elevated py-2.5 pl-9 pr-10 text-sm text-ink-primary placeholder:text-ink-secondary focus:border-[#7565F6] focus:outline-none"
                  />
                  <button
                    type="button"
                    onClick={() => setShowPassword((prev) => !prev)}
                    aria-label={showPassword ? "Hide password" : "Show password"}
                    className="absolute right-2.5 top-1/2 -translate-y-1/2 rounded-md p-1 text-ink-secondary hover:text-ink-primary"
                  >
                    {showPassword ? (
                      <EyeOff className="h-4 w-4" />
                    ) : (
                      <Eye className="h-4 w-4" />
                    )}
                  </button>
                </div>
              </div>

              <div>
                <label
                  htmlFor="signup-role"
                  className="mb-1.5 block text-xs font-semibold text-ink-primary"
                >
                  Role
                </label>
                <div className="relative">
                  <Shield className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#7565F6]" />
                  <select
                    id="signup-role"
                    value={role}
                    onChange={(e) => setRole(e.target.value as UserRole)}
                    className="w-full cursor-pointer rounded-xl border border-borderc bg-elevated py-2.5 pl-9 pr-3 text-sm font-medium text-ink-primary focus:border-[#7565F6] focus:outline-none"
                  >
                    {ROLE_OPTIONS.map((opt) => (
                      <option
                        key={opt.value}
                        value={opt.value}
                        className="bg-card text-ink-primary"
                      >
                        {opt.label}
                      </option>
                    ))}
                  </select>
                </div>
                <p className="mt-1.5 text-[11px] text-ink-secondary">
                  {selectedRoleMeta.description}
                </p>
              </div>

              {needsBranchSelector && (
                <div>
                  <label
                    htmlFor="signup-branch"
                    className="mb-1.5 block text-xs font-semibold text-ink-primary"
                  >
                    Assigned branch{" "}
                    {role === "branch_manager" ? (
                      <span className="text-rose-500">*</span>
                    ) : (
                      <span className="font-normal text-ink-secondary">
                        (optional for all regions)
                      </span>
                    )}
                  </label>
                  {branchesLoading ? (
                    <div className="flex items-center gap-2 rounded-xl border border-borderc bg-elevated px-3 py-2.5 text-xs text-ink-secondary">
                      <Loader2 className="h-3.5 w-3.5 animate-spin text-[#7565F6]" />
                      Loading branches...
                    </div>
                  ) : branches.length > 0 ? (
                    <div className="relative">
                      <Building2 className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#7565F6]" />
                      <select
                        id="signup-branch"
                        value={assignedBranchId}
                        onChange={(e) => setAssignedBranchId(e.target.value)}
                        required={role === "branch_manager"}
                        className="w-full cursor-pointer rounded-xl border border-borderc bg-elevated py-2.5 pl-9 pr-3 text-sm text-ink-primary focus:border-[#7565F6] focus:outline-none"
                      >
                        {role === "regional_manager" && (
                          <option value="" className="bg-card text-ink-primary">
                            All regions
                          </option>
                        )}
                        {branches.map((b) => (
                          <option
                            key={b.branch_id}
                            value={b.branch_id}
                            className="bg-card text-ink-primary"
                          >
                            {b.branch_id} · {b.branch_name} ({b.city})
                          </option>
                        ))}
                      </select>
                    </div>
                  ) : (
                    <div className="space-y-1.5">
                      <div className="relative">
                        <Building2 className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-ink-secondary" />
                        <input
                          id="signup-branch"
                          type="text"
                          value={assignedBranchId}
                          onChange={(e) => setAssignedBranchId(e.target.value)}
                          placeholder="e.g. BR001 (upload branches.csv first)"
                          required={role === "branch_manager"}
                          className="w-full rounded-xl border border-borderc bg-elevated py-2.5 pl-9 pr-3 text-sm text-ink-primary placeholder:text-ink-secondary focus:border-[#7565F6] focus:outline-none"
                        />
                      </div>
                      <p className="text-[11px] text-[#F4AD4E]">
                        No branches found in database yet. Register as Admin first and
                        upload branches.csv to populate branch options.
                      </p>
                    </div>
                  )}
                </div>
              )}

              <button
                type="submit"
                disabled={submitting}
                className="mt-2 inline-flex w-full items-center justify-center gap-2 rounded-xl bg-[#7565F6] px-4 py-2.5 text-sm font-semibold text-white shadow-sm hover:bg-[#6554e6] disabled:cursor-not-allowed disabled:opacity-60"
              >
                {submitting ? (
                  <>
                    <Loader2 className="h-4 w-4 animate-spin" />
                    Creating account...
                  </>
                ) : (
                  <>
                    Create account
                    <ArrowRight className="h-4 w-4" />
                  </>
                )}
              </button>
            </form>

            <div className="mt-6 border-t border-borderc pt-5 text-center text-xs text-ink-secondary">
              Already have an account?{" "}
              <Link
                to="/login"
                className="font-semibold text-[#7565F6] hover:underline dark:text-[#9185FF]"
              >
                Sign in
              </Link>
            </div>
          </div>
        </div>

        <div className="text-center text-xs text-ink-secondary lg:text-left">
          First registered account defaults to Admin when role is omitted
        </div>
      </main>
    </div>
  );
};
