import { Link } from "react-router-dom";
import { Button } from "../../../components/ui/Button";
import { useAuth } from "../../../app/auth";

// Placeholder until the party feed lands.
export function HomePage() {
  const { user } = useAuth();
  return (
    <section className="space-y-4 py-10">
      <h1 className="text-4xl leading-tight">The safe way to party with new people.</h1>
      <p className="text-muted">Small, curated parties hosted by real people. Parties are coming soon.</p>
      {!user && (
        <Link to="/register">
          <Button full>Create your account</Button>
        </Link>
      )}
    </section>
  );
}
