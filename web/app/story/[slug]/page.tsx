import { redirect } from "next/navigation";

/**
 * The feed's StoryCard links to /p/[slug]; this canonicalizes the
 * spec-named /story/[slug] route to the same story page.
 */
export default async function StoryRedirect({
  params,
}: {
  params: Promise<{ slug: string }>;
}) {
  const { slug } = await params;
  redirect(`/p/${slug}`);
}
