"use client";

import { useQuery } from "@tanstack/react-query";
import { StoryView } from "./StoryView";
import { StorySkeleton } from "./StorySkeleton";
import { getPost } from "@/lib/api";

export function StoryLoader({ slug }: { slug: string }) {
  const { data, isLoading } = useQuery({
    queryKey: ["post", slug],
    queryFn: () => getPost(slug),
  });

  if (isLoading || !data) return <StorySkeleton />;
  return <StoryView post={data} />;
}
