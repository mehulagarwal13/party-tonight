import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Megaphone, Repeat, UserPlus } from "lucide-react";
import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { Button } from "../../../components/ui/Button";
import { api, ApiError } from "../../../lib/api";
import { useFlag } from "../../../lib/flags";
import type { AnnouncementOut, PartyOut, StaffMember } from "../../../lib/types";

const fail = (e: unknown) => (e instanceof ApiError ? e.message : "Something went wrong. Try again.");
const Box = ({ icon: Icon, title, children }: { icon: typeof Repeat; title: string; children: React.ReactNode }) => (
  <section className="space-y-3 rounded-2xl border border-border bg-surface p-4">
    <h2 className="flex items-center gap-2 font-serif text-xl"><Icon aria-hidden className="size-5" />{title}</h2>
    {children}
  </section>
);
const input = "h-11 w-full rounded-xl border border-border-strong/40 bg-background px-3 text-base outline-none focus:border-primary";

/** Make the next dates of a regular party. Each copy is a draft you review and submit. */
export function RepeatPanel({ partyId }: { partyId: string }) {
  const navigate = useNavigate();
  const [every, setEvery] = useState("weekly");
  const [count, setCount] = useState(4);
  const go = useMutation({
    mutationFn: () => api<PartyOut[]>(`/host/parties/${partyId}/repeat`, { method: "POST", body: JSON.stringify({ every, count }) }),
    onSuccess: () => navigate("/host"),
  });
  return (
    <Box icon={Repeat} title="Repeat this party">
      <p className="text-sm text-muted">Make the next dates on the same day and time. They arrive as drafts: you check each one and send it for review.</p>
      <div className="grid grid-cols-2 gap-3">
        <label className="text-sm font-medium">How often
          <select className={`${input} mt-1`} value={every} onChange={(e) => setEvery(e.target.value)}>
            <option value="weekly">Every week</option><option value="every_two_weeks">Every 2 weeks</option><option value="every_four_weeks">Every 4 weeks</option>
          </select>
        </label>
        <label className="text-sm font-medium">How many dates
          <select className={`${input} mt-1`} value={count} onChange={(e) => setCount(Number(e.target.value))}>{[1, 2, 3, 4, 6, 8].map((n) => <option key={n}>{n}</option>)}</select>
        </label>
      </div>
      {go.isError && <p role="alert" className="text-sm text-danger">{fail(go.error)}</p>}
      <Button variant="outline" full loading={go.isPending} onClick={() => go.mutate()}>Make {count} draft{count === 1 ? "" : "s"}</Button>
    </Box>
  );
}

/** People who help at the door with their own account: guest list and check-in, nothing else. */
export function TeamPanel({ partyId }: { partyId: string }) {
  const on = useFlag("co_hosts");
  const qc = useQueryClient();
  const key = ["cohosts", partyId];
  const team = useQuery({ queryKey: key, queryFn: () => api<StaffMember[]>(`/host/parties/${partyId}/cohosts`) });
  const [name, setName] = useState("");
  const invite = useMutation({
    mutationFn: () => api(`/host/parties/${partyId}/cohosts`, { method: "POST", body: JSON.stringify({ username: name.trim().replace(/^@/, "") }) }),
    onSuccess: () => { setName(""); void qc.invalidateQueries({ queryKey: key }); },
  });
  const remove = useMutation({
    mutationFn: (u: string) => api(`/host/parties/${partyId}/cohosts/${encodeURIComponent(u)}`, { method: "DELETE" }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: key }),
  });
  if (!on) return null;
  return (
    <Box icon={UserPlus} title="Door team">
      <p className="text-sm text-muted">Invite a verified friend by username. Once they accept, they can see the guest list and check people in. They cannot change the party, see money or cancel anything.</p>
      <ul className="space-y-2">
        {team.data?.map((m) => (
          <li key={m.username} className="flex items-center justify-between gap-3 text-sm"><span>{m.first_name} <span className="text-muted">@{m.username} · {m.accepted ? "on the team" : "invited"}</span></span><button type="button" className="min-h-11 text-muted underline" onClick={() => remove.mutate(m.username)}>Remove</button></li>
        ))}
      </ul>
      <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); if (name.trim()) invite.mutate(); }}>
        <input aria-label="Username to invite" placeholder="@username" value={name} onChange={(e) => setName(e.target.value)} autoCapitalize="none" className={input} />
        <Button type="submit" variant="outline" loading={invite.isPending} disabled={!name.trim()}>Invite</Button>
      </form>
      {invite.isError && <p role="alert" className="text-sm text-danger">{fail(invite.error)}</p>}
    </Box>
  );
}

/** One note to everyone holding a ticket: parking, a new start time, what to bring. */
export function UpdatesPanel({ partyId }: { partyId: string }) {
  const on = useFlag("announcements");
  const qc = useQueryClient();
  const key = ["announcements", partyId];
  const list = useQuery({ queryKey: key, queryFn: () => api<AnnouncementOut[]>(`/parties/${partyId}/announcements`), retry: false });
  const [text, setText] = useState("");
  const send = useMutation({
    mutationFn: () => api<AnnouncementOut>(`/host/parties/${partyId}/announcements`, { method: "POST", body: JSON.stringify({ text: text.trim() }) }),
    onSuccess: () => { setText(""); void qc.invalidateQueries({ queryKey: key }); },
  });
  if (!on) return null;
  return (
    <Box icon={Megaphone} title="Update your guests">
      <p className="text-sm text-muted">Everyone with a ticket gets an alert. Up to 3 updates a day.</p>
      <textarea aria-label="Update for your guests" rows={3} maxLength={500} value={text} onChange={(e) => setText(e.target.value)} placeholder="Parking is on the left. Doors open at 7:30." className="w-full rounded-xl border border-border-strong/40 bg-background p-3 text-base outline-none focus:border-primary" />
      {send.isError && <p role="alert" className="text-sm text-danger">{fail(send.error)}</p>}
      <Button variant="outline" full loading={send.isPending} disabled={text.trim().length < 3} onClick={() => send.mutate()}>Send to everyone with a ticket</Button>
      {list.data && list.data.length > 0 && (
        <ul className="space-y-2 border-t border-border pt-3 text-sm">{list.data.slice(0, 3).map((a) => <li key={a.id}><span className="text-muted">{new Date(a.created_at).toLocaleString()}</span><br />{a.text}</li>)}</ul>
      )}
    </Box>
  );
}
