import { Suspense } from "react";
import { FeedView } from "@/components/FeedView";
import { FeedSkeleton } from "@/components/FeedSkeleton";

export default function HomePage() {
  return (
    <Suspense
      fallback={
        <div className="mx-auto max-w-[1320px] px-4 py-8 sm:px-6">
          <FeedSkeleton />
        </div>
      }
    >
      <FeedView />
    </Suspense>
  );
}
