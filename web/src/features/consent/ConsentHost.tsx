import { useEffect, useRef, useState } from "react";
import { setConsentHandler } from "../../lib/api";
import { EsignSheet } from "./EsignSheet";
import type { ConsentKind } from "./types";

type Ask = { kind: ConsentKind; partyId: string | null; done: (signed: boolean) => void };

/**
 * Mounted once in the app layout. Whenever any API call is answered "consent_required", the
 * signing sheet opens, and the call is repeated once the person has signed. Two calls that need
 * the same document share one sheet.
 */
export function ConsentHost() {
  const [ask, setAsk] = useState<Ask | null>(null);
  const waiting = useRef<Promise<boolean> | null>(null);

  useEffect(() => {
    setConsentHandler((kind, partyId) => {
      waiting.current ??= new Promise<boolean>((resolve) => {
        setAsk({
          kind: kind as ConsentKind,
          partyId,
          done: (signed) => { waiting.current = null; setAsk(null); resolve(signed); },
        });
      });
      return waiting.current;
    });
    return () => setConsentHandler(null);
  }, []);

  if (!ask) return null;
  return <EsignSheet kind={ask.kind} partyId={ask.partyId} onSigned={() => ask.done(true)} onClose={() => ask.done(false)} />;
}
