"use client";

import * as React from "react";
import { StoryLoader } from "@/components/StoryLoader";

export default function StoryPage({
  params,
}: {
  params: Promise<{ slug: string }>;
}) {
  const { slug } = React.use(params);
  return <StoryLoader slug={slug} />;
}
