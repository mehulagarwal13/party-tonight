import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Button } from "../../../../components/ui/Button";
import { Sheet } from "../../../../components/ui/Sheet";
import { Textarea } from "../../../../components/ui/Textarea";
import { api, ApiError } from "../../../../lib/api";

/** One-tap update to everyone with a ticket, without leaving the dashboard. */
export function AnnounceSheet({ party, onClose }: { party: { id: string; title: string } | null; onClose: () => void }) {
  const qc = useQueryClient();
  const [text, setText] = useState("");
  const [done, setDone] = useState(false);
  const send = useMutation({
    mutationFn: () => api(`/host/parties/${party!.id}/announcements`, { method: "POST", body: JSON.stringify({ text: text.trim() }) }),
    onSuccess: () => {
      setDone(true);
      setText("");
      void qc.invalidateQueries({ queryKey: ["host-home"] });
    },
  });
  const close = () => {
    setDone(false);
    send.reset();
    onClose();
  };
  return (
    <Sheet open={!!party} onClose={close} title="Update your guests">
      {done ? (
        <div className="space-y-4 py-2 text-center">
          <p className="font-serif text-xl">Sent</p>
          <p className="text-sm text-muted">Everyone with a ticket for {party?.title} has been told.</p>
          <Button full onClick={close}>Done</Button>
        </div>
      ) : (
        <form onSubmit={(e) => { e.preventDefault(); if (text.trim().length >= 3) send.mutate(); }} className="space-y-3">
          <p className="text-sm text-muted">{party?.title}. Guests get this as an alert.</p>
          <Textarea label="Your message" maxLength={500} value={text} onChange={(e) => setText(e.target.value)} hint="Parking, a time change, what to bring." placeholder="Doors open at 7:30. Parking is on the left." />
          {send.isError && <p role="alert" className="text-sm text-danger">{send.error instanceof ApiError ? send.error.message : "Could not send. Try again."}</p>}
          <Button type="submit" full loading={send.isPending} disabled={text.trim().length < 3}>Send to everyone with a ticket</Button>
        </form>
      )}
    </Sheet>
  );
}
