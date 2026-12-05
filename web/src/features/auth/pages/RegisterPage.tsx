import { zodResolver } from "@hookform/resolvers/zod";
import { useMemo, useState } from "react";
import { useForm } from "react-hook-form";
import { Link, useLocation } from "react-router-dom";
import { z } from "zod";
import { useAuth } from "../../../app/auth";
import { Button } from "../../../components/ui/Button";
import { Input } from "../../../components/ui/Input";
import { AuthShell } from "../components/AuthShell";
import { useT, type T } from "../../../i18n";
import { useAuthForm } from "../useAuthForm";

function makeSchema(t: T) {
  return z.object({
    full_name: z.string().trim().min(1, t("auth.err.name")),
    username: z.string().regex(/^[A-Za-z0-9_]{3,30}$/, t("auth.err.username")),
    email: z.email(t("auth.err.email")),
    password: z.string().min(8, t("auth.err.password")),
    dob: z.string().min(1, t("auth.err.dob")),
    referral_code: z.string().trim().max(20).optional(),
    accepted_terms: z.literal(true, { error: t("auth.err.terms") }),
  });
}
type Values = z.infer<ReturnType<typeof makeSchema>>;

// Latest date of birth that is 18 or older, so the picker cannot choose a younger one.
function maxDob(): string {
  const d = new Date();
  d.setFullYear(d.getFullYear() - 18);
  return d.toISOString().slice(0, 10);
}

export function RegisterPage() {
  const t = useT();
  const { register: signUp } = useAuth();
  const schema = useMemo(() => makeSchema(t), [t]);
  const invited = new URLSearchParams(window.location.search).get("ref") ?? "";
  const [showInvite, setShowInvite] = useState(invited !== "");
  const { register, handleSubmit, setError, formState } = useForm<Values>({ resolver: zodResolver(schema), defaultValues: { referral_code: invited } });
  const run = useAuthForm<Values>(setError, "/verify"); // new accounts go straight to getting verified
  const { errors, isSubmitting } = formState;
  const { search } = useLocation();

  return (
    <AuthShell title={t("auth.join")} subtitle={t("auth.joinText")}>
      <form onSubmit={handleSubmit((v) => run(() => signUp(v)))} className="space-y-4" noValidate>
        <Input label={t("auth.fullName")} autoComplete="name" error={errors.full_name?.message} {...register("full_name")} />
        <Input label={t("auth.username")} autoComplete="username" autoCapitalize="none" error={errors.username?.message} {...register("username")} />
        <Input label={t("auth.email")} type="email" autoComplete="email" inputMode="email" error={errors.email?.message} {...register("email")} />
        <Input label={t("auth.password")} type="password" autoComplete="new-password" error={errors.password?.message} {...register("password")} />
        <Input label={t("auth.dob")} type="date" max={maxDob()} autoComplete="bday" error={errors.dob?.message} {...register("dob")} />
        {showInvite ? (
          <Input label={t("auth.invite")} autoCapitalize="characters" autoComplete="off" error={errors.referral_code?.message} {...register("referral_code")} />
        ) : (
          <button type="button" onClick={() => setShowInvite(true)} className="min-h-11 text-sm text-muted underline">{t("auth.haveInvite")}</button>
        )}
        <div>
          <label className="flex min-h-11 items-start gap-3">
            <input type="checkbox" className="mt-1 size-5 accent-primary" aria-invalid={!!errors.accepted_terms} {...register("accepted_terms")} />
            <span className="text-sm">{t("auth.termsA")} <Link to="/terms" className="underline">{t("auth.termsB")}</Link> {t("auth.termsC")} <Link to="/privacy" className="underline">{t("auth.termsD")}</Link>{t("auth.termsE")}</span>
          </label>
          {errors.accepted_terms && <p role="alert" className="text-sm text-danger">{errors.accepted_terms.message}</p>}
        </div>
        {errors.root && <p role="alert" className="text-sm text-danger">{errors.root.message}</p>}
        <Button type="submit" full loading={isSubmitting}>{t("auth.createBtn")}</Button>
      </form>
      <p className="text-center text-sm text-muted">
        {t("auth.have")} <Link to={`/login${search}`} className="font-medium text-text underline">{t("auth.signIn")}</Link>
      </p>
    </AuthShell>
  );
}
