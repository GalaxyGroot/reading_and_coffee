import { readFileSync } from "node:fs";
import { join } from "node:path";
import { getIssues } from "../../../lib/issues";
import { issuesDir } from "../../../lib/paths.mjs";

export async function getStaticPaths() {
  return (await getIssues()).filter((i) => i.hasCover).map((i) => ({ params: { date: i.date } }));
}

export function GET({ params }: { params: { date: string } }) {
  const bytes = readFileSync(join(issuesDir, params.date!, "cover.jpg"));
  return new Response(bytes, { headers: { "Content-Type": "image/jpeg" } });
}
