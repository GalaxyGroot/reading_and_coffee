import { getIssues } from "../lib/issues";
import { siteUrl } from "../lib/paths.mjs";

const esc = (t: string) => t.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");

export async function GET() {
  const issues = await getIssues();
  const paths = ["/"];
  for (const i of issues) {
    paths.push(`/issues/${i.date}/`, `/issues/${i.date}/headlines/`);
    if (i.hasFull) paths.push(`/issues/${i.date}/full/`);
    for (const a of i.articles) paths.push(`/${a.id}/`);
  }
  const body = paths.map((p) => `  <url><loc>${esc(siteUrl + p)}</loc></url>`).join("\n");
  const xml = `<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n${body}\n</urlset>\n`;
  return new Response(xml, { headers: { "Content-Type": "application/xml" } });
}
