import { ArrowLeft } from "lucide-react";
import { Link, useParams } from "react-router-dom";
import { ThreadView } from "../components/ThreadView";

export function ThreadPage() {
  const { id = "" } = useParams();
  return (
    <div className="mx-auto max-w-2xl">
      <Link to="/messages" className="inline-flex min-h-11 items-center gap-1 text-sm text-muted hover:text-text"><ArrowLeft aria-hidden className="size-4" />All messages</Link>
      <ThreadView threadId={id} />
    </div>
  );
}
