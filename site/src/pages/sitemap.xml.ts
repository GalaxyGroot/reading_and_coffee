import { getIssues } from "../lib/issues";
import { fullEdition, siteUrl } from "../lib/paths.mjs";

export async function GET() {
  const issues = await getIssues();
  const paths = ["/"];
  for (const i of issues) {
    paths.push(`/issues/${i.date}/`, `/issues/${i.date}/headlines/`);
    if (fullEdition && i.meta) paths.push(`/issues/${i.date}/full/`);
    for (const a of i.articles) paths.push(`/${a.id}/`);
  }
  const body = paths.map((p) => `  <url><loc>${siteUrl}${p}</loc></url>`).join("\n");
  const xml = `<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n${body}\n</urlset>\n`;
  return new Response(xml, { headers: { "Content-Type": "application/xml" } });
}
