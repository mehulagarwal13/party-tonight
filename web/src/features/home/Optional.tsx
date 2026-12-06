import { Component, Suspense, type ComponentType, type ReactNode } from "react";
import { lazyPage } from "../../app/lazyPage";
import { Skeleton } from "../../components/ui/Skeleton";

// Pieces other workstreams own (points, quests, the party pass). They load on demand, and a broken
// one hides itself instead of taking the hub down.
export const PartyPass = lazyPage(() => import("../points/components/PartyPass"), "PartyPass");
export const PointsCard = lazyPage(() => import("../points/components/PointsCard"), "PointsCard");
export const QuestList = lazyPage(() => import("../points/components/QuestList"), "QuestList");

class Quiet extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError() {
    return { failed: true };
  }
  render() {
    return this.state.failed ? null : this.props.children;
  }
}

/** Mounts a lazy piece with a skeleton of the right height while it loads. */
export function Slot({ of: C, height = "h-28" }: { of: ComponentType; height?: string }) {
  return (
    <Quiet>
      <Suspense fallback={<Skeleton className={`${height} !rounded-3xl`} />}>
        <C />
      </Suspense>
    </Quiet>
  );
}
