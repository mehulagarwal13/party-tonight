import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { ArrowLeft } from "lucide-react";
import { Link } from "react-router-dom";
import { useAuth } from "../../../app/auth";
import { Avatar } from "../../../components/ui/Avatar";
import { Button } from "../../../components/ui/Button";
import { Input } from "../../../components/ui/Input";
import { api, ApiError } from "../../../lib/api";
import { useT } from "../../../i18n";
import { DeleteAccount } from "../components/DeleteAccount";
import { YourData } from "../components/YourData";
import { AlertSettings } from "../components/AlertSettings";
import { EmailSettings } from "../components/EmailSettings";
import { WalletCard } from "../components/WalletCard";
import { PointsCard } from "../../points/components/PointsCard";
import type { Me } from "../../../lib/types";

type Values = { full_name: string; bio: string; city: string; interests: string; gender: string };

export function MyProfilePage() {
  const { user, logout } = useAuth();
  const t = useT();
  const qc = useQueryClient();
  const [message, setMessage] = useState<string | null>(null);
  const { register, handleSubmit, setError, formState } = useForm<Values>({
    values: user
      ? { full_name: user.full_name, bio: user.bio, city: user.city ?? "", interests: user.interests.join(", "), gender: user.gender ?? "" }
      : undefined,
  });

  const show = (me: Me, text: string) => {
    qc.setQueryData(["me"], me);
    setMessage(text);
  };

  const save = useMutation({
    mutationFn: (v: Values) =>
      api<Me>("/me", {
        method: "PATCH",
        body: JSON.stringify({
          full_name: v.full_name,
          bio: v.bio,
          city: v.city || null,
          gender: v.gender || null,
          interests: v.interests.split(",").map((s) => s.trim()).filter(Boolean),
        }),
      }),
    onSuccess: (me) => show(me, "Saved"),
    onError: (e) => {
      if (!(e instanceof ApiError)) return setMessage("Could not save. Try again.");
      Object.entries(e.fields ?? {}).forEach(([name, msg]) => setError(name as keyof Values, { message: msg }));
      setMessage(e.message);
    },
  });

  const upload = useMutation({
    mutationFn: (file: File) => {
      const body = new FormData();
      body.append("file", file);
      return api<Me>("/me/photo", { method: "PUT", body });
    },
    onSuccess: (me) => show(me, "Photo updated"),
    onError: (e) => setMessage(e instanceof ApiError ? e.message : "Could not upload. Try again."),
  });

  if (!user) return null;
  const { errors } = formState;

  return (
    <section className="space-y-6 py-4">
      <Link to="/me" className="inline-flex min-h-11 items-center gap-1 text-sm text-muted hover:text-text"><ArrowLeft aria-hidden className="size-4" />Hub</Link>
      <div className="flex items-center gap-4">
        <Avatar url={user.photo_url} name={user.full_name} />
        <div className="min-w-0">
          <h1 className="truncate text-2xl">{user.full_name}</h1>
          <Link to={`/u/${user.username}`} className="text-sm text-muted underline">@{user.username} · view public profile</Link>
        </div>
      </div>

      <Link to="/verify" className="flex h-12 items-center justify-between rounded-xl border border-border bg-surface px-5 text-base">
        <span>Verify your account</span>
        <span className="text-sm text-muted">{user.verification_status === "verified" && user.phone_verified ? "Verified ✓" : "Needed to book or host"}</span>
      </Link>

      <PointsCard />
      <WalletCard />
      <Link to="/help/messages" className="flex h-12 items-center justify-between rounded-xl border border-border bg-surface px-5 text-base"><span>Help and my messages</span><span aria-hidden className="text-muted">→</span></Link>
      <Link to="/helping" className="flex h-12 items-center justify-between rounded-xl border border-border bg-surface px-5 text-base"><span>Parties you help with</span><span aria-hidden className="text-muted">→</span></Link>
      <Link to="/following" className="flex h-12 items-center justify-between rounded-xl border border-border bg-surface px-5 text-base"><span>People you follow</span><span aria-hidden className="text-muted">→</span></Link>
      <Link to="/blocked" className="flex h-12 items-center justify-between rounded-xl border border-border bg-surface px-5 text-base"><span>Blocked people</span><span aria-hidden className="text-muted">→</span></Link>
      <Link to="/me/agreements" className="flex h-12 items-center justify-between rounded-xl border border-border bg-surface px-5 text-base"><span>My agreements</span><span aria-hidden className="text-muted">→</span></Link>

      <EmailSettings user={user} />
      <AlertSettings user={user} />

      <label className="inline-flex h-12 cursor-pointer items-center rounded-xl border border-border bg-surface px-5 text-base">
        {upload.isPending ? "Uploading…" : "Change photo"}
        <input
          type="file"
          accept="image/jpeg,image/png,image/webp"
          className="sr-only"
          onChange={(e) => e.target.files?.[0] && upload.mutate(e.target.files[0])}
        />
      </label>

      <form onSubmit={handleSubmit((v) => save.mutate(v))} className="space-y-4" noValidate>
        <Input label="Full name" error={errors.full_name?.message} {...register("full_name")} />
        <div className="space-y-1.5">
          <label htmlFor="bio" className="text-sm font-medium">Bio</label>
          <textarea id="bio" rows={3} maxLength={500} className="w-full rounded-xl border border-border bg-surface p-4 text-base outline-none focus:border-primary" {...register("bio")} />
          {errors.bio && <p role="alert" className="text-sm text-danger">{errors.bio.message}</p>}
        </div>
        <Input label="City" error={errors.city?.message} {...register("city")} />
        <Input label="Interests (comma separated)" error={errors.interests?.message} {...register("interests")} />
        <div className="space-y-1.5">
          <label htmlFor="gender" className="text-sm font-medium">Gender</label>
          <select id="gender" className="h-12 w-full rounded-xl border border-border bg-surface px-4 text-base" {...register("gender")}>
            <option value="">Prefer not to say</option>
            <option value="female">Female</option>
            <option value="male">Male</option>
            <option value="non_binary">Non-binary</option>
          </select>
        </div>
        <Button type="submit" full loading={save.isPending}>Save</Button>
        {message && <p role="status" className="text-center text-sm text-muted">{message}</p>}
      </form>

      <Button variant="outline" full onClick={() => logout()}>{t("profile.signOut")}</Button>
      <YourData />
      <DeleteAccount />
    </section>
  );
}
