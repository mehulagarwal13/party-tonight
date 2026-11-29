import { zodResolver } from "@hookform/resolvers/zod";
import { useForm } from "react-hook-form";
import { Link, useLocation } from "react-router-dom";
import { z } from "zod";
import { useAuth } from "../../../app/auth";
import { Button } from "../../../components/ui/Button";
import { Input } from "../../../components/ui/Input";
import { AuthShell } from "../components/AuthShell";
import { useT } from "../../../i18n";
import { useAuthForm } from "../useAuthForm";

const schema = z.object({
  email: z.email("Enter a valid email"),
  password: z.string().min(1, "Enter your password"),
});
type Values = z.infer<typeof schema>;

export function LoginPage() {
  const t = useT();
  const { login } = useAuth();
  const { register, handleSubmit, setError, formState } = useForm<Values>({ resolver: zodResolver(schema) });
  const run = useAuthForm<Values>(setError);
  const { errors, isSubmitting } = formState;
  const { search } = useLocation(); // keeps ?next= when moving between sign in and sign up

  return (
    <AuthShell title={t("auth.welcome")} subtitle={t("auth.welcomeText")}>
      <form onSubmit={handleSubmit((v) => run(() => login(v.email, v.password)))} className="space-y-4" noValidate>
        <Input label={t("auth.email")} type="email" autoComplete="email" inputMode="email" error={errors.email?.message} {...register("email")} />
        <Input label={t("auth.password")} type="password" autoComplete="current-password" error={errors.password?.message} {...register("password")} />
        {errors.root && <p role="alert" className="text-sm text-danger">{errors.root.message}</p>}
        <Button type="submit" full loading={isSubmitting}>{t("auth.signIn")}</Button>
      </form>
      <p className="text-center text-sm text-muted">
        <Link to={`/forgot-password`} className="block min-h-11 py-3 font-medium text-text underline">{t("auth.forgot")}</Link>
        {t("auth.newHere")} <Link to={`/register${search}`} className="font-medium text-text underline">{t("auth.create")}</Link>
      </p>
    </AuthShell>
  );
}
