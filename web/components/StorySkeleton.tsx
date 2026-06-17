import { Skeleton } from "@/components/ui/skeleton";

export function StorySkeleton() {
  return (
    <div className="mx-auto max-w-[760px] px-4 py-10 sm:px-6">
      <Skeleton className="mb-6 h-4 w-32" />
      <Skeleton className="mb-3 h-5 w-28" />
      <Skeleton className="mb-3 h-10 w-full" />
      <Skeleton className="mb-6 h-10 w-3/4" />
      <Skeleton className="mb-8 aspect-[16/9] w-full rounded-3xl" />
      <div className="mb-8 flex gap-2">
        {Array.from({ length: 4 }).map((_, i) => (
          <Skeleton key={i} className="h-9 w-36 rounded-2xl" />
        ))}
      </div>
      <div className="space-y-4">
        {Array.from({ length: 8 }).map((_, i) => (
          <Skeleton key={i} className="h-4 w-full" />
        ))}
      </div>
    </div>
  );
}
