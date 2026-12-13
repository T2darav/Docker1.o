// Mirrors apps/api/app/accounts/schemas.py. The API is the source of truth; this
// only gives instant feedback. The e2e test fails if the two drift apart.
export const PASSWORD_MIN_LENGTH = 12;
export const PASSWORD_MAX_LENGTH = 128;
export const DISPLAY_NAME_MAX_LENGTH = 80;

export type SignupInput = { email: string; password: string; displayName: string };
export type FieldErrors = Partial<Record<keyof SignupInput, string>>;

export function validateSignup({ email, password, displayName }: SignupInput): FieldErrors {
  const errors: FieldErrors = {};
  if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.trim())) {
    errors.email = "Enter a valid email address.";
  }
  if (password.length < PASSWORD_MIN_LENGTH) {
    errors.password = `Use at least ${PASSWORD_MIN_LENGTH} characters.`;
  } else if (password.length > PASSWORD_MAX_LENGTH) {
    errors.password = `Use at most ${PASSWORD_MAX_LENGTH} characters.`;
  }
  const name = displayName.trim();
  if (!name) errors.displayName = "Enter a display name.";
  else if (name.length > DISPLAY_NAME_MAX_LENGTH) {
    errors.displayName = `Use at most ${DISPLAY_NAME_MAX_LENGTH} characters.`;
  }
  return errors;
}

// Mirrors AgentRunCreate in apps/api/app/agents/schemas.py.
export const BRIEF_MIN_LENGTH = 10;
export const BRIEF_MAX_LENGTH = 2000;
