"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { type FormEvent, useState } from "react";

import { Field } from "@/components/Field";
import { FormError } from "@/components/FormError";
import { api } from "@/lib/api";
import { type FieldErrors, PASSWORD_MIN_LENGTH, validateSignup } from "@/lib/validation";

export default function SignupPage() {
  const router = useRouter();
  const [errors, setErrors] = useState<FieldErrors>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const input = {
      email: String(form.get("email")),
      password: String(form.get("password")),
      displayName: String(form.get("displayName")),
    };
    const fieldErrors = validateSignup(input);
    setErrors(fieldErrors);
    setFormError(null);
    if (Object.keys(fieldErrors).length) return;

    setSubmitting(true);
    try {
      await api.createAccount({
        email: input.email,
        password: input.password,
        display_name: input.displayName,
      });
      router.push("/account?welcome=1");
    } catch (error) {
      setFormError(error instanceof Error ? error.message : "Something went wrong.");
      setSubmitting(false);
    }
  }

  return (
    <div className="narrow">
      <h1>Create account</h1>
      <form onSubmit={onSubmit} noValidate>
        <Field label="Email" name="email" type="email" autoComplete="email" error={errors.email} />
        <Field
          label="Display name"
          name="displayName"
          autoComplete="nickname"
          error={errors.displayName}
        />
        <Field
          label="Password"
          name="password"
          type="password"
          autoComplete="new-password"
          hint={`At least ${PASSWORD_MIN_LENGTH} characters.`}
          error={errors.password}
        />
        <FormError message={formError} />
        <button type="submit" disabled={submitting}>
          {submitting ? "Creating account…" : "Create account"}
        </button>
      </form>
      <p>
        Already have an account? <Link href="/login">Sign in</Link>
      </p>
    </div>
  );
}
